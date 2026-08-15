# Cadre RGPD — ÉpiScope (C4)

## 1. Principe fondateur : aucune donnée personnelle

ÉpiScope ne traite **aucune donnée à caractère personnel** au sens du RGPD
(art. 4.1) : aucune identité, aucune donnée de santé individuelle, aucune
adresse précise. Toutes les données ingérées sont déjà **agrégées et
publiées publiquement** par leurs producteurs (Réseau Sentinelles, Santé
Publique France, Météo-France, Éducation nationale) avant même d'entrer dans
le pipeline ÉpiScope.

Ce document explique comment ce principe est appliqué concrètement dans le
schéma de données et le pipeline d'ingestion, conformément au modèle défini
dans [docs/modele-donnees.md](modele-donnees.md).

## 2. Minimisation par construction (privacy by design)

| Mesure | Application |
|---|---|
| Granularité minimale = maille officielle publiée | Aucune donnée n'est stockée à une maille plus fine que celle déjà publiée par la source (hebdomadaire × région pour les indicateurs sanitaires, quotidien × département pour la météo). Aucune tentative de désagrégation. |
| Pas de champ nominatif dans le schéma | Voir `data_pipeline/database.py` : aucune colonne `nom`, `prenom`, `adresse`, `identifiant_patient` n'existe, structurellement. |
| Pas de collecte directe | ÉpiScope ne collecte rien auprès de personnes : toutes les sources sont des API/fichiers publics tiers déjà anonymisés/agrégés par leur producteur. |
| Rétention | Les données ingérées sont des séries statistiques publiques sans durée de conservation limitée par le RGPD (ce ne sont pas des données personnelles) ; elles sont conservées pour la durée de vie du projet. |

## 3. Sources et base légale

| Source | Producteur | Nature de la donnée | Base légale du producteur (rappel) |
|---|---|---|---|
| Réseau Sentinelles | Inserm / Sorbonne Université | Incidence hebdomadaire agrégée par région, estimée à partir d'un réseau de médecins volontaires | Mission de recherche en santé publique, données publiées agrégées |
| SPF ODISSÉ (ex-Géodes), réseaux OSCOUR et SOS Médecins | Santé Publique France | Taux hebdomadaires agrégés (passages urgences, actes SOS Médecins) par région et pathologie | Mission de service public de surveillance épidémiologique (code de la santé publique) |
| Météo-France | Météo-France | Mesures climatologiques quotidiennes par station officielle | Diffusion de données publiques (Licence Ouverte / Etalab) |
| Calendrier scolaire | Ministère de l'Éducation nationale | Dates de vacances scolaires par académie | Information réglementaire publique |

ÉpiScope, en tant que réutilisateur, applique la Licence Ouverte / Etalab 2.0
sous laquelle ces jeux de données sont publiés (réutilisation libre, mention
de la source).

## 4. Non-réidentification

Le risque de réidentification est structurellement nul pour ce projet :

- la maille géographique la plus fine utilisée est la **région**
  (13 régions métropolitaines) pour les indicateurs sanitaires — un niveau
  d'agrégation qui, croisé avec une semaine calendaire, ne permet
  d'identifier aucun individu ;
- pour la météo (grain département), aucune donnée de santé n'est associée —
  seul un croisement ultérieur avec les indicateurs sanitaires (au grain
  région) est effectué, ce qui dilue encore la granularité ;
- aucune variable quasi-identifiante (âge fin, profession, situation
  familiale) n'est conservée : la tranche d'âge fournie par SPF ODISSÉ est
  utilisée uniquement au global ("Tous âges") lors de l'agrégation vers
  `INDICATEUR_HEBDO`, les tranches d'âge détaillées ne sont pas persistées
  au-delà de la couche brute DuckDB (utile pour audit, jamais exposées par
  l'API).

## 5. Registre de traitement (synthèse)

| Élément | Description |
|---|---|
| Finalité | Prévision de l'incidence grippale régionale à S+1 et assistance à la décision pour un commanditaire de type ARS/groupement hospitalier (projet de certification, aucune mise en production réelle) |
| Responsable de traitement | Candidat RNCP37827 (projet pédagogique, commanditaire fictif) |
| Catégories de données traitées | Statistiques agrégées de santé publique, météorologiques et calendaires — **aucune donnée personnelle** |
| Personnes concernées | Aucune (données déjà agrégées à la source, pas de niveau individuel) |
| Destinataires | API interne `/data` et `/predict` (authentifiées), utilisateurs du dashboard (accès en développement local uniquement) |
| Durée de conservation | Durée de vie du projet ; pas de contrainte RGPD car pas de donnée personnelle |
| Mesures de sécurité | Authentification par clé API sur `/data` (voir `docs/architecture.md` §4), secrets hors dépôt git (`.env` ignoré), base PostgreSQL non exposée publiquement (local uniquement) |
| Transferts hors UE | Aucun (déploiement local, sources françaises) |

## 6. Ce que ce cadre RGPD ne couvre pas (hors périmètre assumé)

- La Brique 2 (agent LLM, Phase 3) interagira avec un service LLM
  potentiellement tiers : le traitement des questions posées par
  l'utilisateur (qui peuvent, en théorie, contenir des informations
  personnelles si l'utilisateur en saisit) sera examiné spécifiquement en
  Phase 3 (C7/C8), avec un garde-fou documenté à ce moment-là.
- Ce projet étant un exercice de certification à déploiement local, aucune
  analyse d'impact (AIPD) n'est requise (absence de traitement de données à
  caractère personnel au sens de l'art. 35 RGPD) ; ce document tient lieu de
  justification de cette absence de nécessité.
