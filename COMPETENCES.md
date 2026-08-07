# Matrice des compétences — RNCP37827 (Développeur en IA)

21 compétences, réparties en 3 blocs. Statuts : ⬜ à faire · 🟨 en cours · ✅ fait
(preuve matérielle présente dans le repo) · 👤 hors périmètre agent (candidat).

Mise à jour à la fin de chaque phase.

## BC01 — Gestion de données

| # | Compétence | Statut | Preuve(s) | Phase |
|---|---|---|---|---|
| C1 | Extraction automatisée de données (Sentinelles, urgences SPF, Météo-France, calendrier scolaire) | ⬜ | `data_pipeline/ingestion/` + logs d'exécution | Phase 1 |
| C2 | Requêtage SQL (PostgreSQL) et big data (DuckDB) sur séries longues | ⬜ | requêtes versionnées `data_pipeline/` + résultats | Phase 1 |
| C3 | Agrégation multi-sources (temporelle hebdo, géographique régionale : incidence × météo × calendrier) | ⬜ | scripts d'agrégation + jeu de données résultant | Phase 1 |
| C4 | Modélisation de BDD conforme RGPD (agrégé public uniquement) | ⬜ | schéma BDD + `docs/rgpd.md` | Phase 1 |
| C5 | API exposant le jeu de données (paginée, authentifiée) | ⬜ | `backend/api_data/` + tests | Phase 1 |

## BC02 — Intelligence artificielle

| # | Compétence | Statut | Preuve(s) | Phase |
|---|---|---|---|---|
| C6 | Veille technologique en IA | 👤 | À produire par le candidat, hors périmètre de cet agent | — |
| C7 | Identifier un service IA (LLM) adapté au besoin | ⬜ | `docs/choix-llm.md` (comparatif documenté) | Phase 3 |
| C8 | Paramétrer le service IA (agent, prompts, RAG) | ⬜ | `backend/agent/` + prompt système + config | Phase 3 |
| C9 | API exposant NOTRE modèle entraîné | ⬜ | `backend/api_predict/` + tests | Phase 2 |
| C10 | Intégrer l'API IA (LLM + modèle) dans l'application | ⬜ | `frontend/` (chat) + `backend/agent/` branché sur `/data` et `/predict` | Phase 4 |
| C11 | Monitorer le modèle (drift, RMSE/MAPE) | ⬜ | `monitoring/` (Evidently) + scénario de dérive documenté | Phase 2 / Phase 5 |
| C12 | Tests automatisés du modèle (seuils MAPE, non-régression, données) | ⬜ | `model/tests/` (pytest) | Phase 2 |
| C13 | CI/CD du modèle (train → eval → registry → deploy) | ⬜ | `.github/workflows/model-ci.yml` | Phase 2 |

## BC03 — Cycle de développement de l'application

| # | Compétence | Statut | Preuve(s) | Phase |
|---|---|---|---|---|
| C14 | Analyser le besoin (cahier des charges) | 🟨 | déjà réalisé hors repo — en attente d'intégration dans `docs/` | Phase 0 |
| C15 | Définir le cadre technique (architecture, modèle de données) | 🟨 | `docs/architecture.md`, `docs/modele-donnees.md` | Phase 0 |
| C16 | Coordonner le développement | ⬜ | ce document + commits + journal de phases | Continu |
| C17 | Concevoir composants et interfaces (frontend, API) | ⬜ | `frontend/` (dashboard) | Phase 4 |
| C18 | Tests automatisés à chaque versionnement | ⬜ | `.github/workflows/app-ci.yml` (lint + tests) | Phase 4 |
| C19 | CD de l'application (build Docker → run local) | ⬜ | `.github/workflows/app-ci.yml` + `docker-compose.yml` | Phase 4 |
| C20 | Surveiller l'application en production (supervision, alerting) | ⬜ | `monitoring/` (Prometheus/Grafana) + healthchecks | Phase 5 |
| C21 | Gérer un incident réel | ⬜ | `INCIDENTS.md` (au moins une entrée réelle documentée) | Continu |

---

## Socle créé en Phase 0

- Structure de dossiers (`backend/`, `data_pipeline/`, `model/`, `frontend/`, `monitoring/`, `docs/`, `.github/workflows/`)
- `docker-compose.yml` (PostgreSQL 16)
- `.env.example`
- `README.md`, `INCIDENTS.md`, `COMPETENCES.md` (ce fichier)
- `docs/architecture.md`, `docs/modele-donnees.md` (C15)
- Dépôt git initialisé
