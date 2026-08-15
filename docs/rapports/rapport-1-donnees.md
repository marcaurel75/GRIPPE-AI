# Rapport 1 — Collecte, stockage et mise à disposition des données

**Certification RNCP37827 — Développeur·euse en intelligence artificielle**
**Candidat :** Joesph Brou · **Projet :** ÉpiScope · **Soutenance :** 20/08/2026 (15 min)
**Compétences couvertes :** C1, C2, C3, C4, C5 (BC01 — Gestion de données)

---

## 1. Contexte et objectif

ÉpiScope est une plateforme de surveillance et de prévision de la grippe
saisonnière, destinée à un commanditaire fictif de type ARS / groupement
hospitalier. La première brique du projet consiste à collecter, stocker et
mettre à disposition, via une API, des indicateurs hebdomadaires régionaux
combinant incidence grippale, passages aux urgences, météo et calendrier
scolaire — sans jamais traiter de donnée personnelle.

Ce rapport couvre l'intégralité de la chaîne de données : de l'extraction
automatisée depuis 4 sources publiques jusqu'à l'API qui sert ces données au
reste de l'application (dashboard, agent conversationnel).

## 2. Sources de données (C1)

Quatre sources publiques, toutes réutilisables sous Licence Ouverte / Etalab
2.0, sont extraites automatiquement par `data_pipeline/ingestion/` :

| Source | Producteur | Grain | Volume réel ingéré |
|---|---|---|---|
| Réseau Sentinelles | Inserm / Sorbonne Université | Hebdomadaire × région, 3 indicateurs (grippe, IRA, gastro) | 56 849 lignes (historique 1984–2026) |
| SPF ODISSÉ (ex-Géodes), OSCOUR & SOS Médecins | Santé Publique France | Hebdomadaire × région × pathologie | 18 576 lignes |
| Météo-France | Météo-France | Quotidien × station (96 départements) | 1 145 415 lignes |
| Calendrier scolaire | Ministère de l'Éducation nationale | Périodes de vacances × académie | 1 287 lignes |

Chaque script d'ingestion (`sentinelles.py`, `urgences_spf.py`,
`meteo_france.py`, `calendrier_scolaire.py`) applique le même principe de
**tolérance aux pannes** : une source qui échoue (timeout, format inattendu)
est journalisée et n'interrompt jamais les autres — chaque appel renvoie un
`IngestionResult` structuré (succès, nombre de lignes, erreur éventuelle),
consommé par l'orchestrateur `run_all.py`.

**Idempotence.** Un incident réel a été détecté après réexécution de
l'ingestion post-installation Docker : `raw_sentinelles` s'est retrouvée à
exactement deux fois son volume attendu, faute d'un `DELETE` avant
insertion. Correctif : chaque `ingest()` rafraîchit désormais complètement
sa table avant d'insérer (ou, pour la météo, uniquement le sous-ensemble de
départements réellement traités par l'appel, pour ne pas effacer un
backfill partiel antérieur). Un test de non-régression
(`data_pipeline/tests/test_ingestion_idempotence.py`) vérifie qu'appeler
`ingest()` deux fois de suite ne double pas le nombre de lignes.

![Extrait de data_pipeline/ingestion/sentinelles.py](screenshots/r1_ingestion.png)

## 3. Stockage (C2, C4)

Le stockage repose sur **deux moteurs complémentaires**, chacun choisi pour
un usage distinct :

- **DuckDB** — couche « big data » embarquée (fichier local, zéro serveur),
  reçoit les données quasi brutes (une ligne par source par observation),
  sur tout l'historique disponible. Sert le requêtage analytique (OLAP) et
  le feature engineering du modèle.
- **PostgreSQL 16** — moteur transactionnel, reçoit le référentiel (régions,
  semaines épidémiologiques) et la table pivot agrégée `indicateur_hebdo`
  qui alimente l'API.

Les deux moteurs sont désormais gérés **entièrement via SQLAlchemy**
(`data_pipeline/database.py`) : modèles déclaratifs pour les deux bases
(`Base` pour PostgreSQL, `BaseDuckDB` pour DuckDB via le dialecte
`duckdb-engine`), sessions ORM pour l'écriture, connexions SQLAlchemy pour
la lecture analytique — aucun accès direct au driver `duckdb` natif dans le
code applicatif, pour une seule et même façon de dialoguer avec les deux
bases.

**Conformité RGPD (C4).** Le schéma est conçu pour qu'aucune donnée
personnelle ne puisse structurellement y entrer :

- granularité minimale = maille déjà publiée par la source (hebdomadaire ×
  région pour le sanitaire, quotidien × département pour la météo) —
  aucune tentative de désagrégation ;
- aucune colonne `nom`, `prénom`, `adresse` ou `identifiant_patient` dans le
  schéma ;
- aucune collecte directe auprès de personnes (toutes les sources sont des
  API/fichiers publics déjà agrégés par leur producteur) ;
- risque de réidentification structurellement nul (maille région, aucune
  variable quasi-identifiante conservée).

Le détail complet (registre de traitement, base légale par source,
non-réidentification) est formalisé dans `docs/rgpd.md`.

![Extrait de data_pipeline/database.py — modèle SQLAlchemy](screenshots/r1_database.png)

## 4. Agrégation multi-sources (C3)

`data_pipeline/aggregation/weekly_regional.py` met les 4 sources au même
grain (région × semaine ISO) et les combine en une seule table pivot
`indicateur_hebdo` :

- **Sentinelles** : pivot indicateur → colonnes (`incidence_grippe`,
  `incidence_ira`, `incidence_gastro`) ;
- **Urgences SPF** : regroupement par pathologie puis pivot (taux passages
  urgences / actes SOS Médecins, par pathologie) ;
- **Météo** : moyenne hebdomadaire des relevés quotidiens par région ;
- **Calendrier scolaire** : calcul d'une **proportion** (0 à 1) d'académies
  de la région en vacances cette semaine-là — pas un booléen, car les zones
  A/B/C sont définies par académie et une région peut en contenir plusieurs
  (ex. Nouvelle-Aquitaine = Bordeaux, Limoges, Poitiers).

Exécuté réellement sur les données ingérées : **30 066 lignes** (région ×
semaine) agrégées, puis **28 340 lignes** upsertées dans PostgreSQL après
résolution des clés région/semaine.

## 5. Requêtage SQL (C2)

Trois requêtes SQL de démonstration ont été écrites et exécutées réellement
contre chaque moteur (`data_pipeline/queries/{postgres,duckdb}/*.sql`, via
`run_query.py`) :

- **PostgreSQL** : top régions par incidence sur la dernière semaine connue,
  etc. — exécutées contre les 28 340 lignes réelles.
- **DuckDB** : pic épidémique par saison grippale, couverture historique par
  source, moyenne mobile longue série — exécutées contre jusqu'à 1,1 million
  de lignes.

**Incident réel** : la requête du pic épidémique par saison utilisait `/`
pour dériver l'année de début de saison à partir du champ `semaine`
(format `AAAASS`) — correct en PostgreSQL (division entière implicite entre
`INTEGER`), mais DuckDB effectue une **division flottante** même entre
entiers, produisant des valeurs comme `1995.51` au lieu de `1995`.
Corrigé par l'opérateur de division entière explicite `//` de DuckDB.
Enseignement retenu : ne jamais supposer qu'une syntaxe SQL se comporte
identiquement d'un moteur à l'autre sans l'exécuter réellement contre le
moteur ciblé.

## 6. Mise à disposition — API `/data` (C5)

`backend/api_data/main.py` expose les données via une API FastAPI :

- `GET /data/regions` — référentiel des 13 régions métropolitaines ;
- `GET /data/indicateurs` — indicateurs hebdomadaires, **paginés**, filtrables
  par région et par année.

![Extrait de backend/api_data/main.py — endpoint /data/indicateurs](screenshots/r1_api_data.png)

**Authentification** par clé API statique (en-tête `X-API-Key`), volontairement
simple pour ce projet à déploiement local (un mécanisme OAuth2/JWT serait
requis pour une mise en production réelle — compromis documenté dans
`docs/architecture.md`).

**Incident réel — tri par défaut.** `page=1` renvoyait initialement les
semaines les plus **anciennes** (tri croissant), soit littéralement les
données de 1984 pour Sentinelles — repéré lors d'un test manuel du
dashboard ("c'est normal ?"). Corrigé par un tri décroissant
(`annee.desc(), numero_semaine_iso.desc()`) : `page=1` renvoie désormais les
semaines les plus récentes, cohérent avec l'attente du frontend et de
l'agent conversationnel.

9 tests pytest (SQLite) couvrent l'authentification (401/422), la
pagination et le filtre région ; validés ensuite en **exécution réelle**
(`uvicorn` + PostgreSQL réel) : pagination, filtre région, rejets d'accès
tous vérifiés en HTTP réel (`curl`).

## 7. Bilan

| # | Compétence | Preuve principale |
|---|---|---|
| C1 | Extraction automatisée | 4 sources, 1,2M+ lignes ingérées réellement, tolérance aux pannes |
| C2 | Requêtage SQL/big data | 6 requêtes (Postgres + DuckDB) exécutées réellement |
| C3 | Agrégation multi-sources | 30 066 lignes région×semaine, calcul de proportion vacances |
| C4 | Modélisation BDD RGPD | Schéma SQLAlchemy sans champ personnel, `docs/rgpd.md` |
| C5 | API du jeu de données | `/data`, paginée, authentifiée, 9 tests + exécution réelle |

Cinq incidents réels ont été rencontrés et corrigés sur ce périmètre
(idempotence de l'ingestion, division entière DuckDB, tri de pagination,
et deux autres détaillés dans `INCIDENTS.md`) — chacun documenté selon le
gabarit Détection → Diagnostic → Correctif → Prévention.
