# ÉpiScope

Plateforme de prévision et d'aide à la décision pour la surveillance épidémiologique
de la grippe saisonnière, développée dans le cadre de la certification **RNCP37827 —
Développeur en Intelligence Artificielle**.

Commanditaire fictif : une ARS / un groupement hospitalier.

## Ce que fait ÉpiScope

1. **Prévision** — un modèle de série temporelle (XGBoost) entraîné par nos soins
   prévoit l'incidence de la grippe à S+1, par région, à partir de la dynamique
   récente, de la météo et du calendrier scolaire.
2. **Explication / conseil** — un agent LLM (LangChain + LangGraph), orchestrant un
   service LLM préexistant, explique les prévisions en langage naturel et oriente
   vers des conseils de prévention (RAG sur les fiches Santé Publique France / Ameli).

## Données et RGPD

Toutes les données utilisées sont **publiques et agrégées** (Réseau Sentinelles,
Santé Publique France / ODISSÉ — ex-Géodes — OSCOUR & SOS Médecins, Météo-France,
calendrier scolaire officiel). **Aucune donnée patient nominative n'est utilisée.**
Le cadre RGPD (minimisation, registre de traitement, non-réidentification) est
documenté dans [docs/rgpd.md](docs/rgpd.md).

## Stack

| Domaine | Choix |
|---|---|
| Langage / API | Python, FastAPI |
| Stockage relationnel | PostgreSQL 16 |
| Stockage séries longues | DuckDB |
| Modèle | XGBoost, split temporel strict |
| Agent IA | LangChain + LangGraph, RAG |
| Frontend | React + TypeScript |
| Déploiement local | Docker Compose |
| CI/CD | GitHub Actions (pipeline modèle et pipeline appli séparés) |
| Supervision | Prometheus, Grafana, Evidently |

## Structure du repo

```
episcope/
├── docs/                        # C14 (en attente), C15 (conception technique), rgpd.md (C4), choix-llm.md (C7)
├── data_pipeline/
│   ├── reference/                # référentiels région/département/académie (C4)
│   ├── ingestion/                 # C1 : Sentinelles, SPF ODISSÉ, Météo-France, calendrier scolaire
│   ├── aggregation/                # C3 : agrégation hebdo x régionale
│   ├── queries/                     # C2 : requêtes SQL PostgreSQL et DuckDB
│   ├── tests/                        # tests pytest (ingestion, agrégation)
│   └── database.py                    # schéma PostgreSQL (SQLAlchemy) + connexions PostgreSQL/DuckDB
├── backend/
│   ├── api_data/main.py           # API du jeu de données (C5) — routes, schémas, auth
│   ├── api_predict/main.py         # API exposant le modèle (C9) — routes, schémas, auth
│   └── agent/                      # Agent LangGraph + RAG (C7, C8, C10)
├── model/model.py         # Feature engineering, entraînement, registre, évaluation (C11, C12, C13)
├── frontend/              # Dashboard React/TS : carte, courbes, prévision, chat (C17, C10)
├── monitoring/            # Prometheus/Grafana provisionnés, drift Evidently (C11, C20)
├── docker/                # Dockerfiles (backend partagé, frontend) — C19
├── .github/workflows/     # Pipelines CI/CD modèle et appli (C13, C18, C19)
├── docker-compose.yml
├── COMPETENCES.md         # Matrice compétence → preuve
└── INCIDENTS.md           # Journal des incidents réels (C21)
```

## Démarrage

```bash
git clone <remote-a-configurer> episcope
cd episcope
cp .env.example .env        # puis renseigner les valeurs
python -m venv .venv
# Windows : .venv\Scripts\activate | macOS/Linux : source .venv/bin/activate
pip install -r requirements.txt
docker compose up -d        # démarre PostgreSQL 16
```

## Phase 1 — Données

```bash
# Ingestion des 4 sources publiques vers DuckDB (C1), puis agrégation
# hebdo x régionale vers PostgreSQL (C3) — nécessite PostgreSQL démarré.
python scripts/ingest_and_aggregate.py

# Requêtes SQL de démonstration (C2)
python -m data_pipeline.queries.run_query postgres/top_regions_derniere_semaine.sql
python -m data_pipeline.queries.run_query duckdb/pic_epidemique_par_saison.sql

# API du jeu de données (C5) — nécessite API_SECRET_KEY dans .env,
# transmise ensuite via l'en-tête HTTP X-API-Key
uvicorn backend.api_data.main:app --reload

# Tests
pytest
```

## Phase 2 — Modèle

```bash
# Entraînement (feature engineering + split temporel strict + XGBoost),
# versionné dans le registre local (C9 support, C13)
python -m model.model

# API de prévision (C9) — nécessite un modèle en production (voir ci-dessus)
uvicorn backend.api_predict.main:app --reload --port 8001

# Monitoring : rapport de dérive + RMSE/MAPE (C11), génère un HTML dans monitoring/rapports/
python -m monitoring.drift_report

# Tests (inclut model/tests : anti-fuite, split temporel, gate de non-régression, qualité des données — C12)
pytest

# CI/CD modèle (C13) : voir .github/workflows/model-ci.yml
# — job "test" : tests unitaires, aucun appel réseau
# — job "train" : ingestion à périmètre réduit + entraînement réel (scripts/ci_train.py),
#   publication de l'artefact modèle
```

**Limite connue** : la météo n'est pour l'instant ingérée que sur la période
récente (`latest-2025-2026`, voir `data_pipeline/ingestion/meteo_france.py`).
Le modèle entraîné sur ce périmètre n'a donc qu'~1,5 an d'historique complet
(incidence × météo × calendrier), ce qui limite sa capacité à généraliser
d'une saison à l'autre — un backfill météo complet (`previous-1950-2024`)
est nécessaire avant un entraînement de qualité production (cf. `INCIDENTS.md`).

## Phase 3 — Assistant (agent IA)

```bash
# Nécessite LLM_API_KEY dans .env (clé API Anthropic, voir docs/choix-llm.md, C7)
python -m backend.agent.agent "Comment se faire vacciner contre la grippe ?"

# Tests (LLM factice, aucun appel réseau/API payant)
pytest backend/agent
```

Voir [docs/choix-llm.md](docs/choix-llm.md) (C7, comparatif et choix du
service LLM) et [docs/demo-agent-c8.md](docs/demo-agent-c8.md) (C8, 4
scénarios réels exécutés avec l'API Anthropic : conseil de prévention,
donnée avec API indisponible, hors périmètre, clarification).

## Phase 4 — Application complète

```bash
# Backend : les 3 API (voir Phases 1-3)
uvicorn backend.api_data.main:app --reload --port 8000
uvicorn backend.api_predict.main:app --reload --port 8001
uvicorn backend.agent.main:app --reload --port 8002

# Frontend (C17) : dashboard (carte régionale, courbe d'incidence,
# prévision, chat) — intègre les 2 briques IA (C10) via les API ci-dessus
cd frontend
cp .env.example .env.local   # ajuster si les API ne sont pas sur localhost
npm install
npm run dev                   # http://localhost:5173
npm run lint && npm run test && npm run build   # C18

# Tout démarrer via Docker (C19) — nécessite PostgreSQL peuplé et un modèle
# entraîné au préalable (voir Phases 1 et 2)
docker compose up -d --build
# api_data :8000, api_predict :8001, agent :8002, frontend :3000
```

CI/CD applicatif (C18/C19) : voir `.github/workflows/app-ci.yml` — tests
backend + lint/tests/build frontend à chaque push, puis build des images
Docker et démarrage réel local avec vérification `/health` (job `build-and-run`).

## Phase 5 — Exploitation

```bash
# Tout démarrer avec supervision (C20) — api_data :8000, api_predict :8001,
# agent :8002, frontend :3000, Prometheus :9090, Grafana :3001 (admin / voir
# GRAFANA_ADMIN_PASSWORD dans .env)
docker compose up -d --build

# Rapport de dérive + scénario d'épidémie précoce (C11), sur données réelles
python -m monitoring.drift_report
python -m monitoring.scenario_derive_episode_atypique
```

Dashboard Grafana provisionné automatiquement
(`monitoring/grafana/provisioning/`) : requêtes/s, taux d'erreurs 5xx,
latence p95, répartition des codes HTTP, par service. Alertes Prometheus
(`monitoring/prometheus/alert_rules.yml`) : service indisponible, taux
d'erreur élevé, latence élevée.

Voir [docs/demo-derive-c11.md](docs/demo-derive-c11.md) (C11, résultat réel
du scénario d'épidémie précoce : RMSE ×36, dérive détectée sur 50% des
features) et [docs/runbook-incident.md](docs/runbook-incident.md) (C21,
procédure de réponse à incident + exemple concret ancré dans un incident
réel du projet).

## Phase 6 — Démonstration de bout en bout

```bash
python scripts/demo_bout_en_bout.py                  # sans appel LLM payant
python scripts/demo_bout_en_bout.py --appel-llm-reel  # + 1 vrai appel Anthropic
```

Exécute et rapporte (OK/ÉCHEC) : agrégation DuckDB, feature engineering,
registre de modèles, RAG local, disponibilité des 3 API, et optionnellement
un appel réel à l'agent. Conçu pour tourner même sans PostgreSQL/Docker
démarrés (chaque étape échoue proprement, cohérent avec la tolérance aux
pannes appliquée dans tout le projet) — voir l'état réel de ce poste de
développement ci-dessous.

## État du projet et point ouvert

Toutes les phases (0 à 6) sont complètes : 16/21 compétences ✅ avec preuve
d'exécution réelle, 4/21 🟨 (code + tests prêts, exécution live en attente
de Docker/PostgreSQL — jamais disponibles sur ce poste de développement
pendant le projet, voir premier incident dans `INCIDENTS.md`), 1/21 👤 (C6,
veille technologique, explicitement à la charge du candidat). Détail
compétence par compétence : [COMPETENCES.md](COMPETENCES.md).

## Avancement et preuves

Voir [COMPETENCES.md](COMPETENCES.md) pour la matrice des 21 compétences et leurs
preuves, et [INCIDENTS.md](INCIDENTS.md) pour le journal des incidents réels
(14 au total) rencontrés pendant le développement.
