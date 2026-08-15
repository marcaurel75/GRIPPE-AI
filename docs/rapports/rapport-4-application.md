# Rapport 4 — Réalisation d'une application intégrant un service d'intelligence artificielle

**Certification RNCP37827 — Développeur·euse en intelligence artificielle**
**Candidat :** Joesph Brou · **Projet :** ÉpiScope · **Soutenance :** 20/08/2026 (20 min, dont démonstration)
**Compétences couvertes :** C15, C16, C17, C18, C19 (BC03 — Cycle de développement de l'application)

---

## 1. Objectif

Ce rapport couvre la réalisation de l'application ÉpiScope dans son
ensemble : le cadrage technique, les interfaces (frontend + API), leur
intégration continue, et leur déploiement conteneurisé — l'assemblage de
toutes les briques présentées dans les rapports précédents (données,
service IA, modèles) en une application utilisable de bout en bout.

## 2. Cadre technique (C15, C16)

### 2.1 Architecture générale

ÉpiScope est composé de 5 grands ensembles, déployés en local via Docker
Compose : ingestion, stockage (PostgreSQL + DuckDB), modèle prédictif,
agent IA, application (API + frontend + supervision). L'architecture
complète, avec schéma de flux, est formalisée dans `docs/architecture.md`
(C15) et le modèle de données dans `docs/modele-donnees.md`.

Décisions structurantes justifiées par écrit :

- **PostgreSQL + DuckDB** plutôt qu'un seul moteur : séparer le
  transactionnel (référentiel + agrégats servis par l'API) de l'analytique
  (séries longues, feature engineering) évite de faire porter à PostgreSQL
  des scans lourds, et évite de faire de DuckDB le moteur d'une API.
- **Docker Compose local**, pas d'orchestrateur cloud — contrainte de
  stack du projet.
- **Deux pipelines CI/CD séparés** (`model-ci.yml` / `app-ci.yml`) : le
  cycle de vie du modèle (entraînement, évaluation, registre) a une
  cadence différente du cycle de vie applicatif (lint, tests, build,
  déploiement) — les mélanger fragiliserait les deux.

### 2.2 Coordination du développement (C16)

Le projet a été développé en 6 phases distinctes, chacune commitée
séparément et documentée en continu :

| Phase | Contenu | Compétences |
|---|---|---|
| 0 | Socle, cadrage technique | C15 |
| 1 | Données (ingestion, stockage, agrégation, API) | C1–C5 |
| 2 | Modèle de prévision | C9, C11–C13 |
| 3 | Agent conversationnel | C7, C8 |
| 4 | Frontend, intégration, CI/CD applicatif | C10, C17–C19 |
| 5 | Supervision, scénario de dérive, runbook | C11, C20, C21 |
| 6 | Démonstration bout-en-bout, bilan final | — |

`COMPETENCES.md` (matrice des 21 compétences → preuve matérielle) et
`INCIDENTS.md` (journal chronologique) sont tenus à jour à chaque phase —
c'est cette traçabilité continue qui constitue la preuve principale de
C16.

## 3. Interfaces — frontend et API (C17)

### 3.1 Frontend (React 19 + TypeScript + Vite)

Quatre composants principaux, chacun consommant une API réelle :

| Composant | Rôle | API consommée |
|---|---|---|
| `RegionGrid` | Carte régionale simplifiée (13 régions), sélection | — (données statiques) |
| `IncidenceChart` | Courbe d'incidence observée (Recharts) | `GET /data/indicateurs` |
| `ForecastPanel` | Déclenche et affiche la prévision S+1 | `POST /predict` |
| `ChatPanel` | Assistant conversationnel, journal de routage affiché | `POST /agent/chat` |

Un composant `SupervisionPanel` complète le tableau de bord (rapport 5).
Le client HTTP (`frontend/src/api/client.ts`) est entièrement typé
(TypeScript), avec des types alignés sur les schémas Pydantic réels des 3
API (`frontend/src/api/types.ts`).

![Extrait de frontend/src/components/ForecastPanel.tsx](screenshots/r4_forecastpanel.png)

### 3.2 API (FastAPI)

Trois API indépendantes (`backend/api_data`, `backend/api_predict`,
`backend/agent`), chacune volontairement autonome (auth et schémas
dupliqués plutôt que partagés) pour rester des services déployables et
testables séparément — voir rapports 1 et 3 pour le détail de chacune.

## 4. Tests automatisés à chaque versionnement (C18)

`.github/workflows/app-ci.yml`, distinct de `model-ci.yml` (C13), 3 jobs :

- **`backend-tests`** : `pytest backend -q` — les 3 API (aucun appel réseau
  réel, PostgreSQL mocké via SQLite, LLM factice).
- **`frontend-tests`** : `npm run lint` + `npm run test` (vitest, 13 tests)
  + `npm run build` (compilation TypeScript stricte).
- **`build-and-run`** (dépend des deux précédents) : construit les images
  Docker puis démarre réellement la stack sur le runner CI, vérifie les
  endpoints `/health`.

![Extrait de .github/workflows/app-ci.yml](screenshots/r4_ci.png)

Au total, **52 tests pytest** (backend) et **13 tests vitest** (frontend)
couvrent authentification, pagination, garde-fous métier (historique
insuffisant, région inconnue, modèle absent), résilience aux pannes
réseau, et mémoire multi-tours de l'agent.

## 5. Déploiement conteneurisé (C19)

`docker-compose.yml` orchestre **7 services** : PostgreSQL, 3 API
(`api_data`, `api_predict`, `agent`), `frontend`, `prometheus`, `grafana`.
Les 3 API partagent une même image (`docker/backend.Dockerfile`), le
frontend a un build multi-stage dédié (`docker/frontend.Dockerfile`, build
Vite + serveur statique).

Chaque service applicatif a un **healthcheck** Docker (Python :
`urllib.request` sur `/health` ; frontend : `wget --spider`), et
`depends_on: condition: service_healthy` garantit qu'un service ne démarre
pas avant que ses dépendances (notamment PostgreSQL) soient réellement
prêtes.

![Extrait de docker-compose.yml — healthchecks et dépendances](screenshots/r4_compose.png)

**Vérifié réellement** (une fois Docker installé en cours de projet) :
`docker compose build` (4 images) puis `up` (7 conteneurs) — tous
`healthy`/`Up`, frontend et Grafana confirmés accessibles en HTTP, les 3
API confirmées « up » dans les cibles Prometheus.

### 5.1 Quatre incidents réels détectés lors de cette vérification en conditions réelles

Ces bugs n'étaient **invisibles par les tests automatisés seuls**
(SQLite, mocks) et n'ont émergé qu'une fois l'application réellement
démarrée en conteneurs — une confirmation concrète que les tests avec
double ne suffisent pas à eux seuls à garantir un fonctionnement correct
en production :

1. **Ingestion non idempotente** (détaillé rapport 1).
2. **`/predict` échouait sur la semaine la plus récente** (délai de
   publication Sentinelles, détaillé rapport 1).
3. **Aucun CORS configuré** : `curl -X OPTIONS` avec en-tête `Origin`
   renvoyait `405` au lieu d'une réponse de pré-vol — le dashboard réel
   aurait été **intégralement bloqué** par le navigateur. Les tests
   frontend (fetch mocké) ne passent jamais par le vrai mécanisme CORS,
   donc ne pouvaient pas le détecter. Corrigé : `CORSMiddleware` sur les 3
   API, whitelist explicite des origines (pas de wildcard).
4. **DuckDB monté en lecture seule dans Docker** : `/predict` renvoyait un
   500 (invisible en local hors conteneur) — `get_duckdb_connection()`
   ouvrait toujours la connexion en lecture-écriture, y compris pour la
   requête calendrier appelée en lecture seule depuis un volume `:ro`.
   Corrigé par un paramètre `read_only` explicite.

## 6. Démonstration (prévue en séance, ~10 min)

1. **`docker compose up -d`** — les 7 conteneurs démarrent, `docker compose
   ps` montre tous les services `healthy`/`Up`.
2. **Dashboard** (`http://localhost:3000`) — sélection d'une région sur la
   carte, courbe d'incidence réelle qui se met à jour, clic sur « Obtenir
   la prévision S+1 » (appel `/predict` réel, affichage de l'intervalle de
   confiance).
3. **Assistant** — question posée dans le chat, réponse réelle de l'agent,
   journal de routage visible.
4. **CI/CD** — montrer un run de `app-ci.yml` (jobs `backend-tests`,
   `frontend-tests`, `build-and-run`) et le contenu de `docker-compose.yml`
   (healthchecks, dépendances).

## 7. Bilan

| # | Compétence | Preuve principale |
|---|---|---|
| C15 | Cadre technique | `docs/architecture.md`, `docs/modele-donnees.md`, validés en pratique par 6 phases |
| C16 | Coordination du développement | 6 phases commitées, `COMPETENCES.md`/`INCIDENTS.md` à jour en continu |
| C17 | Composants et interfaces | 4 composants React + 3 API, 12 tests vitest |
| C18 | Tests à chaque versionnement | `app-ci.yml`, 52 tests pytest + 13 tests vitest |
| C19 | CD de l'application | `docker compose build`/`up` réels, 7/7 conteneurs healthy |
