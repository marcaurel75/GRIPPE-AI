# Matrice des compétences — RNCP37827 (Développeur en IA)

21 compétences, réparties en 3 blocs. Statuts : ⬜ à faire · 🟨 en cours · ✅ fait
(preuve matérielle présente dans le repo) · 👤 hors périmètre agent (candidat).

Mise à jour à la fin de chaque phase.

## Bilan final (mise à jour post-Docker)

**20/21 ✅ · 1/21 🟨**

Docker/PostgreSQL, indisponibles sur ce poste pendant les Phases 1 à 6
(WSL2 non installé), ont été installés en cours de projet à la demande du
candidat. Toutes les preuves jusque-là partielles (C2, C4, C5, et la
vérification live de C9) ont été refaites en conditions réelles : voir
« Réalisé après installation de Docker » ci-dessous — 4 nouveaux incidents
réels y ont été détectés et corrigés (ingestion non idempotente, délai de
publication Sentinelles cassant `/predict`, absence de CORS bloquant le
dashboard réel).

Il ne reste que **C14** (cahier des charges) : le candidat l'a annoncé
comme déjà réalisé hors repo dès le lancement du projet, mais ne l'a
jamais transmis malgré la demande explicite en Phase 0 — `docs/cahier-des-charges.md`
reste un placeholder en attente de ce fichier.

C6 (veille), initialement écartée du périmètre de cet agent sur consigne
explicite du candidat en début de projet, a finalement été traitée sur
demande ultérieure du candidat (voir `docs/veille.md`).

## BC01 — Gestion de données

| # | Compétence | Statut | Preuve(s) | Phase |
|---|---|---|---|---|
| C1 | Extraction automatisée de données (Sentinelles, urgences SPF, Météo-France, calendrier scolaire) | ✅ | `data_pipeline/ingestion/` — 4 sources exécutées réellement : Sentinelles 56 849 lignes, SPF ODISSÉ 18 576, calendrier scolaire 1 287, Météo-France 1 145 415 (96 départements) | Phase 1 |
| C2 | Requêtage SQL (PostgreSQL) et big data (DuckDB) sur séries longues | ✅ | `data_pipeline/queries/` — 3 requêtes PostgreSQL **et** 3 requêtes DuckDB exécutées réellement contre des données réelles (28 340 lignes Postgres 1984-2026, jusqu'à 1,1M lignes DuckDB) | Phase 1 |
| C3 | Agrégation multi-sources (temporelle hebdo, géographique régionale : incidence × météo × calendrier) | ✅ | `data_pipeline/aggregation/weekly_regional.py` — exécuté sur données réelles : 30 059 lignes (région × semaine) ; tests pytest sur cas synthétique (proportion académies en vacances, moyennes météo) | Phase 1 |
| C4 | Modélisation de BDD conforme RGPD (agrégé public uniquement) | ✅ | `data_pipeline/database.py` (schéma SQLAlchemy) + `docs/rgpd.md` ; tables créées et peuplées réellement sur PostgreSQL 16 (28 340 lignes `indicateur_hebdo`, 13 régions) | Phase 1 |
| C5 | API exposant le jeu de données (paginée, authentifiée) | ✅ | `backend/api_data/` — 9 tests pytest (SQLite) + **exécution réelle** (uvicorn + PostgreSQL) : pagination, filtre région, rejet 401/422 sans clé, tous vérifiés en HTTP réel | Phase 1 |

## BC02 — Intelligence artificielle

| # | Compétence | Statut | Preuve(s) | Phase |
|---|---|---|---|---|
| C6 | Veille technologique en IA | ✅ | `docs/veille.md` — 5 sujets (agents LangGraph, forecasting épidémio, monitoring ML, réglementation IA santé, suivi du choix LLM), sources réelles datées, avec impact explicite sur les décisions du projet | — |
| C7 | Identifier un service IA (LLM) adapté au besoin | ✅ | `docs/choix-llm.md` — comparatif documenté (Claude/GPT/Mistral/open-weight), choix Anthropic Claude justifié | Phase 3 |
| C8 | Paramétrer le service IA (agent, prompts, RAG) | ✅ | `backend/agent/` (state, tools à appel natif, graph LangGraph agent↔tools, prompt anti-hallucination) — agent à tool-calling natif, le LLM décide lui-même des outils à appeler (retravaillé le 2026-08-10 suite retour : l'agent ne doit jamais être routé/répondu à sa place) — 12 tests pytest (LLM factice) + **exécution réelle avec l'API Anthropic** sur 4 scénarios (`docs/demo-agent-c8.md`), logs de routage réels | Phase 3 |
| C9 | API exposant NOTRE modèle entraîné | ✅ | `backend/api_predict/` (POST /predict, auth, écrit dans `Prevision`) — 8 tests pytest + **exécution réelle** contre PostgreSQL (prévision Bretagne 2026-S32 : 34,0 [25,4-42,6], persistée en base) | Phase 2 |
| C10 | Intégrer l'API IA (LLM + modèle) dans l'application | ✅ | `backend/agent/main.py` (API `/agent/chat`, testée réellement en HTTP) + `frontend/src/components/{ForecastPanel,ChatPanel}.tsx` (appellent `/predict` et `/agent/chat`) | Phase 4 |
| C11 | Monitorer le modèle (drift, RMSE/MAPE) | ✅ | `monitoring/drift_report.py` (Evidently) + `monitoring/scenario_derive_episode_atypique.py` — scénario d'épidémie précoce exécuté réellement (`docs/demo-derive-c11.md`) : dérive détectée (50% des features), RMSE ×36 par rapport aux conditions normales | Phase 2 / Phase 5 |
| C12 | Tests automatisés du modèle (seuils MAPE, non-régression, données) | ✅ | `model/tests/` — 15 tests pytest (anti-fuite, split temporel strict, gate de non-régression, qualité des données) | Phase 2 |
| C13 | CI/CD du modèle (train → eval → registry → deploy) | ✅ | `.github/workflows/model-ci.yml` (jobs test + train), `model/model.py`, `scripts/ci_train.py` — exécuté réellement en local (entraînement réel, promotion réussie) | Phase 2 |

## BC03 — Cycle de développement de l'application

| # | Compétence | Statut | Preuve(s) | Phase |
|---|---|---|---|---|
| C14 | Analyser le besoin (cahier des charges) | 🟨 | **En attente du candidat** : annoncé comme déjà réalisé hors repo mais jamais fourni malgré la demande explicite (voir résumé Phase 0) — placeholder dans `docs/cahier-des-charges.md` | Phase 0 |
| C15 | Définir le cadre technique (architecture, modèle de données) | ✅ | `docs/architecture.md`, `docs/modele-donnees.md` — cadre validé en pratique par les 5 phases construites dessus (séparation des 2 briques IA, choix PostgreSQL/DuckDB, schéma) | Phase 0 |
| C16 | Coordonner le développement | ✅ | 6 commits structurés par phase, `COMPETENCES.md`/`INCIDENTS.md` tenus à jour en continu, décisions techniques documentées et justifiées par écrit à chaque étape | Continu |
| C17 | Concevoir composants et interfaces (frontend, API) | ✅ | `frontend/` (React/TS, Vite) : `RegionGrid`, `IncidenceChart`, `ForecastPanel`, `ChatPanel` — 12 tests pytest/vitest, build TS réussi | Phase 4 |
| C18 | Tests automatisés à chaque versionnement | ✅ | `.github/workflows/app-ci.yml` (jobs `backend-tests`, `frontend-tests` : lint + tests unitaires à chaque push) | Phase 4 |
| C19 | CD de l'application (build Docker → run local) | ✅ | `docker/`, `docker-compose.yml` (5 services applicatifs + Postgres + Prometheus + Grafana) — **`docker compose build` + `up` exécutés réellement**, 7/7 conteneurs `healthy`/`Up` ; `.github/workflows/app-ci.yml` (job `build-and-run`) | Phase 4 |
| C20 | Surveiller l'application en production (supervision, alerting) | ✅ | Les 3 API instrumentées (`prometheus-fastapi-instrumentator`, `/metrics` vérifié réellement) ; `monitoring/prometheus/` (scrape + 3 règles d'alerte), `monitoring/grafana/` (dashboard provisionné, 5 panneaux) ; healthchecks Docker sur les 5 services applicatifs | Phase 5 |
| C21 | Gérer un incident réel | ✅ | `INCIDENTS.md` — 14 incidents réels documentés ; `docs/runbook-incident.md` (procédure + exemple concret ancré dans un incident réel du projet) | Continu |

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
- `data_pipeline/database.py` : schéma PostgreSQL (SQLAlchemy) + connexions PostgreSQL/DuckDB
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

- `model/model.py` : feature engineering (lags, moyenne mobile, météo,
  calendrier de la semaine cible connu à l'avance) — garde-fou anti-fuite
  testé (`model/tests/test_features.py`) ; split temporel STRICT, entraînement
  XGBoost, gate de non-régression (bat la baseline persistance + ne dégrade
  pas de plus de 5% la version en production), registre local versionné ;
  RMSE, MAE, MAPE (avec gestion des cibles nulles)
- Entraînement réel exécuté sur les données de la Phase 1 (30 059 lignes
  agrégées) : le modèle n'a pas battu la baseline sur cette fenêtre de test
  (creux saisonnier estival, historique météo limité à ~1,5 an) — le gate a
  correctement refusé la promotion, preuve que C12/C13 fonctionnent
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

## Réalisé en Phase 3 (C7, C8)

- `docs/choix-llm.md` : comparatif documenté (appel d'outils, français,
  résidence des données, coût, intégration LangChain) entre Claude, GPT,
  Mistral et un modèle open-weight auto-hébergé ; choix motivé d'Anthropic
  Claude, avec limite assumée documentée (pas de résidence UE garantie)
- `backend/agent/rag/corpus/` : 4 fiches de prévention **réelles**,
  récupérées et attribuées (Ameli.fr, Santé publique France) — vaccination,
  gestes barrières, symptômes/consultation, définition/saisonnalité ;
  `backend/agent/rag/fetch_corpus.py` documente comment les re-télécharger
- `backend/agent/rag/retriever.py` : recherche RAG par embeddings — Chroma
  en mémoire (pas de `persist_directory`, réindexé depuis `corpus/` à
  chaque démarrage : corpus petit et statique, moins cher qu'un index
  persistant à resynchroniser) + embeddings locaux via fastembed (modèle
  ONNX multilingue, pré-téléchargé au build de l'image Docker, aucun appel
  réseau à l'inférence). Remplace l'ancien index TF-IDF (scikit-learn) —
  toujours un choix valide pour un corpus de cette taille, mais des
  embeddings sémantiques captent mieux les reformulations/synonymes ; pas
  de clé API tierce nécessaire (Anthropic ne propose pas d'API
  d'embeddings, cf. `docs/choix-llm.md`)
- `backend/agent/agent.py` : agent à appel d'outils natif (fichier unique :
  état, graphe, construction du LLM, cache process-wide, CLI) — un seul
  cycle `chatbot` (LLM + outils liés via tool-calling) ↔ `tools` (exécute les
  appels demandés). Le LLM décide LUI-MÊME, à chaque tour, quel outil
  appeler (et avec quels arguments) ou s'il répond ; outils
  `get_incidence` (→ `/data`), `get_forecast` (→ `/predict`),
  `search_advice` (→ RAG), déclarés en `@tool` LangChain (validation du
  code région structurelle, dans l'outil). **Retravaillé le 2026-08-10** :
  la v1 (conservée dans l'historique de `docs/demo-agent-c8.md`)
  pré-classait l'intention via un prompt séparé et générait certaines
  réponses (refus hors-périmètre, clarification par défaut) directement en
  Python — corrigé suite à un retour direct sur la conception ("l'agent
  doit générer les réponses lui-même, on ne doit jamais décider à sa
  place"). Bénéfice collatéral réel : la v1 ne pouvait pas exprimer
  "données ET prévision" dans la même requête (taxonomie d'intentions
  fixe) ; la v2 le fait naturellement (le LLM appelle les deux outils dans
  le même tour, cf. scénario 4 de `docs/demo-agent-c8.md`)
- `backend/agent/prompts.py` : prompt système anti-hallucination (ne
  répondre qu'à partir des résultats de ses propres appels d'outils,
  distinguer observation vs prévision, refuser le hors-périmètre,
  demander une clarification plutôt que deviner une région)
- `backend/agent/logging_routage.py` : journal structuré de chaque décision
  de routage (nœud, décision, détails) — `intention`/`region_code_insee`
  renvoyés par l'API sont désormais dérivés a posteriori des outils
  réellement appelés par le LLM (traçabilité uniquement, ne pilote rien)
- `backend/agent/tests/` : 13 tests pytest avec LLM factice (réponse
  directe sans outil, appel d'un ou plusieurs outils dans le même tour,
  validation structurelle du code région, résilience à un outil en échec,
  mémoire multi-tours via checkpointer)
- **Exécution réelle avec l'API Anthropic** (`docs/demo-agent-c8.md`) sur 4
  scénarios : conseil de prévention (RAG réel + réponse fidèle aux fiches),
  question hors périmètre, clarification demandée pour une prévision sans
  région précisée, données ET prévision en un seul tour (Bretagne, `/data`
  et `/predict` réellement démarrés)
- 1 incident réel documenté : réponse JSON de classification entourée de
  balises markdown par Claude, cassant le parsing — détecté au premier
  appel réel, corrigé, test de non-régression ajouté (voir `INCIDENTS.md`)
- **Point ouvert** : `get_incidence`/`get_forecast` nécessitent les API
  `/data`/`/predict` démarrées (donc PostgreSQL, toujours en attente de
  Docker) pour un scénario "données"/"prévision" bout-en-bout complet — déjà
  démontré en dégradation propre (scénario 2), sera revérifié en conditions
  normales dès Docker installé

## Réalisé en Phase 4 (C10, C17, C18, C19)

- `backend/agent/main.py` : API `/agent/chat` (C10), testée réellement en
  HTTP (uvicorn + curl) avec l'API Anthropic — routage, RAG et réponse
  fidèle aux fiches obtenus de bout en bout via HTTP
- `frontend/` (React 19 + TypeScript + Vite) : `RegionGrid` (carte
  régionale simplifiée, 13 régions), `IncidenceChart` (Recharts, données
  réelles via `/data`), `ForecastPanel` (appelle `/predict`, C10),
  `ChatPanel` (appelle `/agent/chat`, C10, affiche le journal de routage)
- `frontend/src/api/client.ts` : client HTTP typé vers les 3 API réelles
- 12 tests vitest (React Testing Library, fetch mocké) : sélection de
  région, affichage/erreurs des graphiques, prévision (succès et 503),
  chat, construction correcte des requêtes API
- `docker/backend.Dockerfile` (image partagée api_data/api_predict/agent),
  `docker/frontend.Dockerfile` (multi-stage Vite build + serveur statique),
  `docker-compose.yml` étendu (4 services applicatifs + Postgres, volumes
  pour le modèle/DuckDB)
- `.github/workflows/app-ci.yml` (C18/C19) : jobs `backend-tests` (pytest,
  aucun réseau), `frontend-tests` (lint + vitest + build), `build-and-run`
  (`docker compose build` puis `up` réel + vérification `/health` sur le
  runner CI, `docker compose down` en nettoyage)
- 3 nouveaux incidents réels documentés dans `INCIDENTS.md` : timeout du
  pool de tests vitest par défaut, erreur de compilation TS
  (`erasableSyntaxOnly`), événement de démarrage FastAPI cassant les tests
  api_data par appel réel à PostgreSQL (corrigé, migration vers `lifespan`)
- **Point ouvert (inchangé)** : `docker compose build`/`up` réels sur ce
  poste en attente de Docker — validés par lecture (YAML syntaxiquement
  correct) et seront exécutés pour de vrai dès Docker installé, ou via
  `app-ci.yml` sur un vrai runner GitHub Actions (Docker déjà disponible
  nativement là-bas)

## Réalisé en Phase 5 (C11, C20, C21)

- Instrumentation Prometheus des 3 API (`prometheus-fastapi-instrumentator`)
  — `/metrics` vérifié réellement (requêtes, latence, taille) via TestClient
- `monitoring/prometheus/prometheus.yml` (scrape des 3 services) et
  `alert_rules.yml` (3 règles : service indisponible, taux d'erreur élevé,
  latence élevée)
- `monitoring/grafana/provisioning/` : datasource Prometheus auto-provisionnée
  + dashboard "ÉpiScope — Vue d'ensemble" (5 panneaux), JSON/YAML validés
- `docker-compose.yml` : ajout des services `prometheus` et `grafana` +
  `healthcheck` sur les 5 services applicatifs (Python : `urllib.request` ;
  frontend : `wget --spider`)
- `monitoring/scenario_derive_episode_atypique.py` : scénario de dérive
  (épidémie précoce, décile haut de la cible décalé à mi-octobre) exécuté
  réellement — dérive détectée (50% des features), RMSE 397,4 vs ~11 en
  conditions normales (`docs/demo-derive-c11.md`)
- `docs/runbook-incident.md` (C21) : procédure générale (détection → triage
  → mitigation → communication → post-mortem) + exemple concret basé sur un
  incident réel du projet (démarrage FastAPI / PostgreSQL indisponible)
- 1 nouvel incident réel documenté dans `INCIDENTS.md` : conflit de version
  `prometheus-fastapi-instrumentator` cassant toute la suite de tests
  (corrigé, épinglage de version) — **9 incidents réels au total**
- **Point ouvert (inchangé)** : Prometheus/Grafana non démarrés réellement
  sur ce poste (Docker) — instrumentation et configuration validées
  indépendamment (tests + lecture syntaxique)

## Réalisé en Phase 6 (finalisation)

- `scripts/demo_bout_en_bout.py` : script de démonstration de bout en bout,
  exécuté réellement — 5/7 étapes réussies sans Docker (agrégation
  DuckDB, feature engineering, registre de modèles, RAG local, API agent
  joignable) ; 2 échecs attendus et documentés (`/data`, `/predict`
  nécessitent PostgreSQL)
- Revue finale de la matrice : C15 et C16 repassés à ✅ (cadre technique
  validé en pratique par 5 phases, coordination démontrée par l'historique
  de commits et la documentation continue) ; C14 laissé 🟨 en l'absence du
  fichier annoncé par le candidat
- 1 dernier incident réel documenté dans `INCIDENTS.md` : les 3 scripts
  `scripts/*.py` (dont celui utilisé par `model-ci.yml`) ne fonctionnaient
  pas tels que documentés sans `PYTHONPATH` explicite — corrigé dans les 3
  scripts, y compris celui invoqué par la CI réelle (jamais encore exécutée
  sur un vrai runner, le repo n'ayant pas de remote GitHub) — **10 incidents
  réels au total**
- README.md consolidé avec les instructions de toutes les phases
- **Point ouvert final** : Docker/PostgreSQL n'ont jamais été disponibles
  sur ce poste de développement pendant tout le projet — toutes les
  briques qui en dépendent (upsert PostgreSQL réel, API `/data`/`/predict`
  en conditions réelles, `docker compose build/up` réel, Prometheus/Grafana
  démarrés) sont codées, testées indépendamment (SQLite, mocks, lecture
  syntaxique) mais pas vérifiées en conditions réelles sur ce poste. Elles
  le seront dès Docker installé, ou automatiquement au premier push vers un
  remote GitHub (Docker nativement disponible sur les runners Actions).

## Réalisé pour C6 (sur demande explicite du candidat, hors plan de phases initial)

- `docs/veille.md` : veille ciblée sur 5 sujets directement mobilisés par le
  projet — architecture d'agents LangGraph (bonnes pratiques 2026),
  prévision épidémiologique (XGBoost vs deep learning), monitoring ML
  (Evidently et écosystème), cadre réglementaire IA santé (AI Act,
  guide HAS/CNIL février 2026), suivi du choix Claude vs GPT (C7)
- Chaque source (recherche web réelle, 2026) est reliée explicitement à une
  décision ou une limite déjà documentée dans le projet (ex : la
  littérature confirme que XGBoost est un choix défendable pour ce cas
  d'usage ; le guide HAS/CNIL ne s'applique pas à ÉpiScope — projet non
  déployé, commanditaire fictif — mais ses principes de minimisation sont
  déjà respectés par `docs/rgpd.md`)
- Assume explicitement ses limites : veille ponctuelle datée
  (2026-08-09), pas un dispositif continu — canaux à suivre pour
  poursuivre indiqués en fin de document

## Réalisé après installation de Docker (C2, C4, C5, C9 en conditions réelles ; C19 complet)

WSL2 puis Docker Desktop installés en cours de projet à la demande du
candidat (voir résumé de session). Toutes les briques jusque-là bloquées
par l'indisponibilité de PostgreSQL ont été vérifiées en conditions
réelles :

- **C4** : `docker compose up -d postgres`, puis agrégation + upsert réel
  depuis DuckDB (déjà ingéré en Phase 1) vers PostgreSQL — **28 340 lignes**
  `indicateur_hebdo` réparties sur les 13 régions (2 180 semaines chacune,
  1984-2026), vérifiées par requête SQL directe dans le conteneur
- **C2** : les 3 requêtes PostgreSQL (`data_pipeline/queries/postgres/*.sql`)
  exécutées réellement contre ces 28 340 lignes ; les 3 requêtes DuckDB
  ré-exécutées pour confirmer qu'elles fonctionnent toujours après la
  correction du bug d'idempotence (voir incident ci-dessous)
- **C5** : `uvicorn backend.api_data.main:app` réellement démarré contre
  PostgreSQL — pagination, filtre région et rejets 401/422 vérifiés en
  HTTP réel (`curl`)
- **C9** : modèle déjà en production (`v20260808131003`) servi réellement
  via `/predict` contre PostgreSQL — prévision Bretagne 2026-S32 : 34,0
  [25,4-42,6], persistée dans la table `Prevision` et relue par requête SQL
- **C10** : l'agent, interrogé en conditions réelles avec les 3 API
  démarrées, appelle effectivement `/predict` (décision de routage
  `get_forecast_ok`) et restitue les vrais chiffres tout en distinguant
  clairement observation (absente) et prévision (obtenue) — confirme le
  garde-fou anti-hallucination en conditions réelles, pas seulement
  simulées
- **C19** : `docker compose build` (4 images) puis `up` (7 conteneurs :
  Postgres, 3 API, frontend, Prometheus, Grafana) exécutés réellement —
  tous `healthy` ou `Up`, frontend et Grafana confirmés accessibles en
  HTTP, les 3 API confirmées "up" dans les cibles Prometheus

4 nouveaux incidents réels détectés et corrigés pendant cette vérification
(voir `INCIDENTS.md` pour le détail complet de chacun) :

1. **Ingestion non idempotente** : relancer l'ingestion dupliquait les
   lignes de `raw_sentinelles`/`raw_urgences_spf` dans DuckDB (aucun
   `DELETE` avant `INSERT`) — corrigé (rafraîchissement complet par
   source), données existantes dédupliquées sans reperdre le backfill
   météo déjà réalisé, test de non-régression ajouté
2. **`/predict` échouait sur la semaine la plus récente** : le Réseau
   Sentinelles publie avec un délai réel, donc la dernière semaine connue
   en base n'a parfois pas encore d'incidence — corrigé (la "semaine de
   référence" est la dernière semaine avec incidence connue, pas la
   dernière ligne), test de non-régression ajouté
3. **Aucun CORS configuré** : le dashboard React réel aurait été
   intégralement bloqué par le navigateur (toutes origines croisées vers
   les 3 API) — détecté par un vrai `curl -X OPTIONS` avec en-tête
   `Origin`, corrigé sur les 3 API (whitelist explicite, pas de wildcard)
4. **DuckDB monté en lecture seule dans Docker** : `/predict` renvoyait un
   500 en conditions réelles (`docker compose up`), invisible en local
   hors conteneur — `get_duckdb_connection()` ignorait le mode lecture
   seule du volume Docker ; corrigé (paramètre `read_only` explicite)
5. **`/data/indicateurs` renvoyait les données de 1984** : tri par défaut
   croissant sur un historique Sentinelles réel remontant à 1984 — `page=1`
   renvoyait les toutes premières semaines connues au lieu des plus
   récentes, détecté par un test manuel du dashboard/agent, corrigé (tri
   inversé + réordonnancement chronologique côté graphique)

**Total : 14 incidents réels documentés dans `INCIDENTS.md`.**

Ces bugs — tous réels, tous détectés uniquement parce que l'exécution en
conditions réelles est devenue possible — confirment que les 34 tests
automatisés qui passaient déjà (SQLite, LLM factice, fetch mocké) ne
suffisaient pas à eux seuls à garantir un fonctionnement correct en
production : un rappel concret de la limite des tests avec double
(mocks/SQLite) par rapport à une vérification d'intégration réelle.

**Point ouvert restant : C14 uniquement**, en attente du fichier cahier
des charges annoncé par le candidat mais jamais transmis.
