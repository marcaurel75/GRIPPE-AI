# Matrice des compétences — RNCP37827 (Développeur en IA)

21 compétences, réparties en 3 blocs. Statuts : ⬜ à faire · 🟨 en cours · ✅ fait
(preuve matérielle présente dans le repo) · 👤 hors périmètre agent (candidat).

Mise à jour à la fin de chaque phase.

## BC01 — Gestion de données

| # | Compétence | Statut | Preuve(s) | Phase |
|---|---|---|---|---|
| C1 | Extraction automatisée de données (Sentinelles, urgences SPF, Météo-France, calendrier scolaire) | ✅ | `data_pipeline/ingestion/` — 4 sources exécutées réellement : Sentinelles 56 849 lignes, SPF ODISSÉ 18 576, calendrier scolaire 1 287, Météo-France 1 145 415 (96 départements) | Phase 1 |
| C2 | Requêtage SQL (PostgreSQL) et big data (DuckDB) sur séries longues | 🟨 | `data_pipeline/queries/` — 3 requêtes DuckDB exécutées avec succès sur données réelles (28 327 à 1,1M lignes) ; 3 requêtes PostgreSQL écrites et testées logiquement, exécution réelle en attente de PostgreSQL (voir `INCIDENTS.md`) | Phase 1 |
| C3 | Agrégation multi-sources (temporelle hebdo, géographique régionale : incidence × météo × calendrier) | ✅ | `data_pipeline/aggregation/weekly_regional.py` — exécuté sur données réelles : 30 059 lignes (région × semaine) ; tests pytest sur cas synthétique (proportion académies en vacances, moyennes météo) | Phase 1 |
| C4 | Modélisation de BDD conforme RGPD (agrégé public uniquement) | 🟨 | `data_pipeline/models.py` (schéma SQLAlchemy) + `docs/rgpd.md` ; création réelle des tables PostgreSQL en attente de Docker (voir `INCIDENTS.md`) | Phase 1 |
| C5 | API exposant le jeu de données (paginée, authentifiée) | 🟨 | `backend/api_data/` — 9 tests pytest (auth, pagination, filtre région) passent contre un moteur SQL réel (SQLite) ; vérification contre PostgreSQL/uvicorn en conditions réelles en attente de Docker | Phase 1 |

## BC02 — Intelligence artificielle

| # | Compétence | Statut | Preuve(s) | Phase |
|---|---|---|---|---|
| C6 | Veille technologique en IA | 👤 | À produire par le candidat, hors périmètre de cet agent | — |
| C7 | Identifier un service IA (LLM) adapté au besoin | ⬜ | `docs/choix-llm.md` (comparatif documenté) | Phase 3 |
| C8 | Paramétrer le service IA (agent, prompts, RAG) | ⬜ | `backend/agent/` + prompt système + config | Phase 3 |
| C9 | API exposant NOTRE modèle entraîné | ✅ | `backend/api_predict/` (POST /predict, auth, écrit dans `Prevision`) — 7 tests pytest ; exécution live contre PostgreSQL en attente de Docker | Phase 2 |
| C10 | Intégrer l'API IA (LLM + modèle) dans l'application | ⬜ | `frontend/` (chat) + `backend/agent/` branché sur `/data` et `/predict` | Phase 4 |
| C11 | Monitorer le modèle (drift, RMSE/MAPE) | ✅ | `monitoring/drift_report.py` (Evidently) — rapport réel généré sur données réelles (drift détecté : 50% des features, transition saisonnière hiver→été) ; scénario de dérive actif Phase 5 | Phase 2 / Phase 5 |
| C12 | Tests automatisés du modèle (seuils MAPE, non-régression, données) | ✅ | `model/tests/` — 15 tests pytest (anti-fuite, split temporel strict, gate de non-régression, qualité des données) | Phase 2 |
| C13 | CI/CD du modèle (train → eval → registry → deploy) | ✅ | `.github/workflows/model-ci.yml` (jobs test + train), `model/registry.py`, `scripts/ci_train.py` — exécuté réellement en local (entraînement réel, promotion réussie) | Phase 2 |

## BC03 — Cycle de développement de l'application

| # | Compétence | Statut | Preuve(s) | Phase |
|---|---|---|---|---|
| C14 | Analyser le besoin (cahier des charges) | 🟨 | déjà réalisé hors repo — en attente d'intégration dans `docs/` | Phase 0 |
| C15 | Définir le cadre technique (architecture, modèle de données) | 🟨 | `docs/architecture.md`, `docs/modele-donnees.md` | Phase 0 |
| C16 | Coordonner le développement | 🟨 | ce document + commits + journal de phases (Phase 0, Phase 1) | Continu |
| C17 | Concevoir composants et interfaces (frontend, API) | ⬜ | `frontend/` (dashboard) | Phase 4 |
| C18 | Tests automatisés à chaque versionnement | ⬜ | `.github/workflows/app-ci.yml` (lint + tests) | Phase 4 |
| C19 | CD de l'application (build Docker → run local) | ⬜ | `.github/workflows/app-ci.yml` + `docker-compose.yml` | Phase 4 |
| C20 | Surveiller l'application en production (supervision, alerting) | ⬜ | `monitoring/` (Prometheus/Grafana) + healthchecks | Phase 5 |
| C21 | Gérer un incident réel | ✅ | `INCIDENTS.md` — 2 incidents réels documentés (Docker/PostgreSQL indisponibles ; bug de division entière DuckDB dans une requête C2) | Continu |

---

## Socle créé en Phase 0

- Structure de dossiers (`backend/`, `data_pipeline/`, `model/`, `frontend/`, `monitoring/`, `docs/`, `.github/workflows/`)
- `docker-compose.yml` (PostgreSQL 16)
- `.env.example`
- `README.md`, `INCIDENTS.md`, `COMPETENCES.md` (ce fichier)
- `docs/architecture.md`, `docs/modele-donnees.md` (C15)
- Dépôt git initialisé

## Réalisé en Phase 1 (C1, C2, C3, C4, C5)

- `data_pipeline/reference/` : référentiels région/département/académie (dérivés
  d'API officielles — geo.api.gouv.fr, data.education.gouv.fr)
- `data_pipeline/models.py`, `data_pipeline/db.py` : schéma PostgreSQL (SQLAlchemy) + connexion DuckDB
- `docs/rgpd.md` : cadre RGPD (C4)
- `data_pipeline/ingestion/{sentinelles,urgences_spf,meteo_france,calendrier_scolaire}.py` :
  4 scripts d'extraction, tolérants aux pannes, exécutés réellement (C1)
- `data_pipeline/aggregation/weekly_regional.py` : agrégation hebdo × régionale (C3),
  exécutée réellement (30 059 lignes)
- `data_pipeline/queries/{postgres,duckdb}/*.sql` + `run_query.py` : requêtes SQL (C2)
- `backend/api_data/` : API `/data` paginée, authentifiée par clé API (C5)
- `data_pipeline/tests/`, `backend/api_data/tests/` : 15 tests pytest (tolérance
  aux pannes réseau, logique d'agrégation, auth/pagination API)
- `scripts/ingest_and_aggregate.py` : point d'entrée Phase 1
- Mise à jour de `docs/modele-donnees.md` (§3bis, ajustements faits en implémentant)
  et `INCIDENTS.md` (2 incidents réels)
- **Point ouvert** : Docker/PostgreSQL indisponibles sur ce poste au moment de la
  Phase 1 (voir `INCIDENTS.md`) — le code et les tests sont prêts, l'exécution
  réelle de l'upsert PostgreSQL et de l'API contre PostgreSQL reste à faire dès
  Docker installé (`scripts/ingest_and_aggregate.py` + `uvicorn backend.api_data.main:app`)

## Réalisé en Phase 2 (C9, C11, C12, C13)

- `model/features.py` : feature engineering (lags, moyenne mobile, météo,
  calendrier de la semaine cible connu à l'avance) — garde-fou anti-fuite
  testé (`model/tests/test_features.py`)
- `model/train.py`, `model/registry.py` : split temporel STRICT, entraînement
  XGBoost, gate de non-régression (bat la baseline persistance + ne dégrade
  pas de plus de 5% la version en production), registre local versionné
- Entraînement réel exécuté sur les données de la Phase 1 (30 059 lignes
  agrégées) : le modèle n'a pas battu la baseline sur cette fenêtre de test
  (creux saisonnier estival, historique météo limité à ~1,5 an) — le gate a
  correctement refusé la promotion, preuve que C12/C13 fonctionnent
- `model/evaluate.py` : RMSE, MAE, MAPE (avec gestion des cibles nulles)
- `model/tests/` : 15 tests pytest (anti-fuite, split temporel non-aléatoire
  et reproductible, gate de non-régression testé dans les deux sens, qualité
  des données)
- `backend/api_predict/` : API `/predict` (C9), écrit dans la table
  `Prevision` ; 7 tests pytest (auth, région inconnue, historique
  insuffisant, absence de modèle en production, prévision réussie,
  idempotence)
- `monitoring/drift_report.py` : rapport Evidently (data drift +
  performance de régression) réellement généré sur les données Phase 1
- `.github/workflows/model-ci.yml`, `scripts/ci_train.py` : pipeline CI/CD
  du modèle — job `test` (aucun réseau) + job `train` (ingestion à périmètre
  réduit + entraînement réel), exécuté et validé en local
- 2 nouveaux incidents réels documentés dans `INCIDENTS.md` (test `/predict`
  faussement positif par état de registre partagé ; cf. aussi le point
  ouvert Postgres, toujours valable)
- **Point ouvert (inchangé)** : exécution live de `/predict` contre
  PostgreSQL en attente de Docker. **Limite connue** : backfill météo
  partiel (période récente uniquement) — un entraînement de qualité
  production nécessite le backfill complet (`previous-1950-2024`), plus
  coûteux en temps (voir `README.md`, section Phase 2)
