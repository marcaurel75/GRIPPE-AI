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
Santé Publique France / Géodes OSCOUR & SOS Médecins, Météo-France, calendrier
scolaire officiel). **Aucune donnée patient nominative n'est utilisée.** Le cadre
RGPD (minimisation, registre de traitement, non-réidentification) est documenté
dans [docs/modele-donnees.md](docs/modele-donnees.md).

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
├── docs/                # C14 (cahier des charges) et C15 (conception technique)
├── data_pipeline/        # Ingestion et agrégation (C1, C2, C3)
├── backend/
│   ├── api_data/         # API du jeu de données (C5)
│   ├── api_predict/      # API exposant le modèle (C9)
│   └── agent/            # Agent LangGraph + RAG (C7, C8, C10)
├── model/                 # Entraînement, tests, monitoring (C11, C12, C13)
├── frontend/              # Dashboard React/TS (C17)
├── monitoring/            # Prometheus/Grafana, alerting (C20)
├── .github/workflows/     # Pipelines CI/CD modèle et appli (C13, C18, C19)
├── docker-compose.yml
├── COMPETENCES.md         # Matrice compétence → preuve
└── INCIDENTS.md           # Journal des incidents réels (C21)
```

## Démarrage (Phase 0)

```bash
git clone <remote-a-configurer> episcope
cd episcope
cp .env.example .env        # puis renseigner les valeurs
python -m venv .venv
# Windows : .venv\Scripts\activate | macOS/Linux : source .venv/bin/activate
docker compose up -d        # démarre PostgreSQL 16
```

Les instructions d'ingestion (Phase 1), d'entraînement (Phase 2), d'agent (Phase 3)
et de lancement complet de l'application (Phase 4) seront ajoutées au fur et à
mesure des phases, avec un script de démonstration de bout en bout en Phase 6.

## Avancement et preuves

Voir [COMPETENCES.md](COMPETENCES.md) pour la matrice des 21 compétences et leurs
preuves, et [INCIDENTS.md](INCIDENTS.md) pour le journal des incidents réels
rencontrés pendant le développement.
