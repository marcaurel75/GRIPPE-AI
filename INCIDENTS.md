# Journal des incidents — ÉpiScope (C21)

Ce journal recense les **incidents réels** rencontrés pendant le développement
(bugs bloquants, échecs d'ingestion, dérives de données, pannes de service, etc.),
au fil de l'eau, dès la première ligne de code. Rien n'est reconstitué a posteriori.

Chaque entrée suit la structure : **Détection → Diagnostic → Correctif → Prévention**.

## Gabarit

```
## [YYYY-MM-DD] Titre court de l'incident

- **Contexte** : où / quand / quel composant
- **Détection** : comment l'incident a été identifié (log, alerte, test en échec, usage manuel...)
- **Diagnostic** : cause racine
- **Correctif** : action corrective appliquée, avec lien vers le commit/PR
- **Prévention** : ce qui a été mis en place pour éviter la récidive (test, garde-fou, alerte...)
- **Impact** : sévérité / durée / composants affectés
```

---

## [2026-08-07] Docker/PostgreSQL indisponibles au démarrage de la Phase 1

- **Contexte** : lancement de la Phase 1 (ingestion + agrégation), tentative de
  `docker compose up -d` pour démarrer PostgreSQL 16 avant d'exécuter
  `scripts/ingest_and_aggregate.py`.
- **Détection** : `docker --version` et `docker compose version` échouent
  (« terme non reconnu ») dans le shell du poste de développement. Vérification
  complémentaire : ni PostgreSQL natif, ni WSL2 ne sont installés non plus
  (`psql`, `wsl -l -v` absents).
- **Diagnostic** : le poste de développement n'a jamais eu Docker Desktop
  provisionné ; ce n'est pas une régression mais un prérequis d'environnement
  manquant, non documenté avant cet incident.
- **Correctif** : installation de Docker Desktop laissée à la charge de
  l'utilisateur (droits admin, WSL2, redémarrage requis — non automatisable
  sans risque depuis un script). En attendant, tout le code Phase 1 (schéma,
  ingestion, agrégation, requêtes, API) a été développé et testé
  indépendamment de PostgreSQL : l'ingestion des 4 sources a été exécutée
  réellement contre DuckDB (95 559 lignes au total), et l'agrégation/API ont
  été validées par tests pytest sur SQLite/DuckDB éphémères. L'exécution
  bout-en-bout contre PostgreSQL reste à faire dès Docker disponible.
- **Prévention** : ajouter une vérification de prérequis (`docker`, `docker
  compose`) au tout début du README Phase 0 dans un futur projet, avant de
  commencer le développement applicatif.
- **Impact** : aucune perte de données ni régression ; retard sur la
  démonstration bout-en-bout de C4/C5 uniquement, sans bloquer le reste du
  développement Phase 1.

## [2026-08-08] `saison_debut` non entier dans la requête DuckDB des pics épidémiques

- **Contexte** : `data_pipeline/queries/duckdb/pic_epidemique_par_saison.sql`
  (C2), exécutée pour la première fois contre les données Sentinelles
  réellement ingérées (28 327 lignes, historique 1984-2026).
- **Détection** : exécution manuelle de la requête (`run_query.py`) — la
  colonne `saison_debut` affichait des valeurs comme `1995.51` au lieu d'une
  année entière (`1995`).
- **Diagnostic** : contrairement à PostgreSQL, l'opérateur `/` de DuckDB
  effectue une **division flottante** même entre deux entiers (`semaine /
  100` renvoie un float). La requête avait été écrite avec un réflexe
  PostgreSQL (division entière implicite entre `INTEGER`), jamais vérifié
  contre le moteur réellement ciblé.
- **Correctif** : remplacement de `/` par l'opérateur de division entière
  explicite `//` de DuckDB dans le calcul de `saison_debut`
  (`data_pipeline/queries/duckdb/pic_epidemique_par_saison.sql`). Réexécuté
  avec succès : `saison_debut`/`saison_fin` sont désormais des entiers
  (ex. pic Bretagne 1995-1996 : 5103 pour 100 000 habitants, semaine 199551).
- **Prévention** : ne pas supposer qu'une syntaxe SQL a un comportement
  identique d'un moteur à l'autre (ici PostgreSQL vs DuckDB) — toujours
  exécuter une requête contre le moteur cible réel avant de la considérer
  correcte, ce qui est désormais systématique via `run_query.py`.
- **Impact** : bug détecté et corrigé avant tout usage en aval (API, futur
  dashboard) ; aucune donnée erronée n'a été exposée.

## [2026-08-08] Test `/predict` faussement positif à cause de l'état réel du registre local

- **Contexte** : `backend/api_predict/tests/test_api_predict.py::test_predict_sans_modele_en_production`
  (C9/C12), censé vérifier qu'un appel à `/predict` sans modèle en
  production renvoie `503`.
- **Détection** : `pytest` en échec après l'entraînement réel de plusieurs
  versions du modèle (`model/train.py`, `scripts/ci_train.py`) — le test
  recevait `200` au lieu de `503`.
- **Diagnostic** : ce test n'utilisait pas le fixture `registre_temporaire`
  (registre isolé dans un `tmp_path`), contrairement aux autres tests du
  même fichier. Il lisait donc le **vrai** `model/artifacts/registry.json`
  du poste de développement, qui contenait déjà une version promue en
  production suite aux entraînements réels effectués pendant la Phase 2 —
  rendant l'hypothèse du test ("registre vide") fausse dans cet
  environnement précis.
- **Correctif** : ajout du fixture `registre_temporaire` à ce test, comme
  aux autres (`backend/api_predict/tests/test_api_predict.py`).
- **Prévention** : tout test touchant un état global mutable partagé avec
  l'environnement réel (ici, un registre de modèles écrit sur disque) doit
  explicitement isoler cet état (fixture dédiée), jamais supposer un état
  initial "propre" par défaut.
- **Impact** : aucun — détecté avant tout commit, corrigé immédiatement,
  aucune régression fonctionnelle réelle (l'API se comportait correctement,
  seul le test était mal isolé).

## [2026-08-08] Premier appel réel à l'API Anthropic : crédit insuffisant puis JSON mal parsé

- **Contexte** : premier appel réel de l'agent (`backend/agent/agent.py`, C8)
  à l'API Anthropic (Claude), après configuration de `LLM_API_KEY` dans `.env`.
- **Détection (1/2)** : le premier appel a échoué avec
  `anthropic.BadRequestError: ... Your credit balance is too low`.
- **Diagnostic (1/2)** : compte Anthropic sans crédit disponible (API
  facturée à la consommation, distincte d'un abonnement Claude.ai).
- **Correctif (1/2)** : crédit ajouté par l'utilisateur sur
  console.anthropic.com (Plans & Billing) — aucune action côté code.
- **Détection (2/2)** : une fois le crédit ajouté, l'appel a bien atteint
  l'API, mais l'agent a répondu "hors périmètre" à une question de
  prévention légitime ("Comment se faire vacciner contre la grippe...").
  Log : `classify_intent : réponse LLM non-JSON, repli sur hors_perimetre`.
- **Diagnostic (2/2)** : Claude a entouré sa réponse JSON de balises
  markdown (```` ```json ... ``` ````) malgré la consigne du prompt de
  classification ("réponds uniquement avec un objet JSON, sans texte
  autour"). `json.loads()` échouait sur ces balises, déclenchant le repli
  de sécurité sur `hors_perimetre` — un comportement sûr (pas de fausse
  donnée) mais incorrect ici.
- **Correctif (2/2)** : ajout de `_extraire_json()`
  (`backend/agent/graph.py`) qui retire les balises ```` ``` ````/```` ```json ````
  avant de parser. Test de non-régression ajouté
  (`test_reponse_json_entouree_de_balises_markdown_est_quand_meme_parsee`).
- **Prévention** : ne jamais faire confiance à un format de sortie LLM
  sans le nettoyer avant parsing, même avec une consigne explicite dans le
  prompt — ce comportement (balises markdown autour du JSON) est connu et
  documenté chez plusieurs fournisseurs de LLM.
- **Impact** : aucune fausse information exposée (le garde-fou anti-
  hallucination a correctement refusé de répondre plutôt que d'halluciner),
  mais l'agent répondait "hors périmètre" à tort sur des questions
  légitimes tant que le correctif n'était pas appliqué.

## [2026-08-08] Tests frontend (vitest) : timeout du pool "forks" par défaut

- **Contexte** : première exécution de `npm run test` (frontend/, C18)
  après mise en place de vitest.
- **Détection** : les 5 fichiers de test échouaient tous avec
  `[vitest-pool-runner]: Timeout waiting for worker to respond`, sans
  qu'aucun test ne s'exécute réellement.
- **Diagnostic** : le pool par défaut de vitest (`forks`, isolation par
  sous-processus Node) n'arrive pas à démarrer ses workers dans cet
  environnement de développement sandboxé (restriction probable sur la
  création de sous-processus).
- **Correctif** : `pool: 'threads'` explicitement dans `vite.config.ts`
  (isolation par threads plutôt que par process) — les 12 tests passent
  alors normalement, sans changement de comportement des tests eux-mêmes.
- **Prévention** : si un environnement de développement/CI se révèle
  restrictif sur les sous-processus, tester le pool `threads` en premier
  recours pour vitest.
- **Impact** : aucun, détecté et corrigé avant tout commit.

## [2026-08-08] Build frontend : `ApiError` incompatible avec `erasableSyntaxOnly`

- **Contexte** : première exécution de `npm run build` (frontend/, C18/C19)
  après écriture du client API (`frontend/src/api/types.ts`).
- **Détection** : `tsc -b` échoue avec `TS1294: This syntax is not allowed
  when 'erasableSyntaxOnly' is enabled`, sur la déclaration de
  `class ApiError` utilisant une propriété de paramètre de constructeur
  (`constructor(message: string, public statusCode: number)`).
- **Diagnostic** : le template Vite généré active `erasableSyntaxOnly`
  (option TypeScript récente qui interdit toute syntaxe ayant un effet à
  l'exécution au-delà du simple retrait des types, dont les propriétés de
  paramètre de constructeur — cette syntaxe assigne implicitement
  `this.statusCode`, ce n'est pas purement "erasable").
- **Correctif** : déclaration explicite du champ `statusCode` et
  assignation dans le corps du constructeur, au lieu du raccourci
  `public statusCode` en paramètre.
- **Prévention** : avec les templates TypeScript récents
  (`erasableSyntaxOnly`), éviter les raccourcis de classe ayant un effet
  d'exécution (propriétés de paramètre, `enum` non-const, etc.).
- **Impact** : aucun, détecté et corrigé avant tout commit (le build
  n'avait encore jamais réussi).

## [2026-08-08] Événement de démarrage FastAPI casse 7 tests api_data

- **Contexte** : ajout d'une initialisation automatique du schéma
  PostgreSQL au démarrage de `backend/api_data/main.py` et
  `backend/api_predict/main.py` (utile en local et pour le smoke-test
  Docker de la CD, C19), via `@app.on_event("startup")`.
- **Détection** : `pytest backend/api_data` échoue immédiatement sur les 7
  tests avec `sqlalchemy.exc.OperationalError: connection to server at
  "localhost" ... Connection refused`.
- **Diagnostic** : `TestClient(app)` utilisé en gestionnaire de contexte
  (`with TestClient(app) as test_client:`) déclenche réellement l'événement
  de démarrage — qui appelait `init_postgres_schema()` ciblant le VRAI
  moteur PostgreSQL (`data_pipeline.db.get_postgres_engine()`), non
  remplacé par la session SQLite de test.
- **Correctif** : `monkeypatch.setattr(main_module, "init_postgres_schema",
  lambda: None)` dans les fixtures `client` des deux suites de tests (le
  schéma SQLite de test est déjà créé séparément par ailleurs). Remplacement
  de `@app.on_event` (déprécié) par un gestionnaire `lifespan` explicite à
  cette occasion.
- **Prévention** : tout événement de démarrage d'application touchant une
  ressource externe réelle (base de données, service tiers) doit être
  neutralisable explicitement dans les tests — ne pas supposer que les
  dependency overrides FastAPI couvrent aussi le cycle de vie de l'appli.
- **Impact** : aucun en dehors des tests (détecté avant tout commit) ; a
  confirmé que le smoke-test de démarrage réel (utile pour la CD, C19)
  fonctionne comme prévu quand PostgreSQL est disponible.

## [2026-08-08] `prometheus-fastapi-instrumentator` casse toute la suite de tests

- **Contexte** : installation de `prometheus-fastapi-instrumentator` (C20,
  Phase 5) pour exposer `/metrics` sur les 3 API.
- **Détection** : `pip install` affiche un avertissement de conflit
  (`fastapi 0.115.5 requires starlette<0.42.0,>=0.40.0, but you have
  starlette 1.5.0`) ; `pytest` échoue ensuite immédiatement à la collection
  avec `TypeError: Router.__init__() got an unexpected keyword argument
  'on_startup'` sur les 3 API.
- **Diagnostic** : la dernière version de `prometheus-fastapi-instrumentator`
  (8.1.0) exige `starlette>=1.0.0`, une version majeure incompatible avec
  `fastapi==0.115.5` (API interne de `Router` différente) — l'installer a
  silencieusement mis à niveau `starlette` et cassé FastAPI dans son
  ensemble, pas seulement l'instrumentation ajoutée.
- **Correctif** : réinstallation de `starlette` dans la plage compatible
  (`>=0.40.0,<0.42.0`), puis épinglage de
  `prometheus-fastapi-instrumentator==7.1.0` (dernière version compatible
  avec cette plage) dans `requirements.txt`.
- **Prévention** : après l'ajout de toute nouvelle dépendance, relancer
  immédiatement `pytest` avant de continuer — un conflit de version peut
  casser des modules qui n'ont rien à voir avec la fonctionnalité ajoutée.
- **Impact** : aucun, détecté avant tout commit ; toute la suite (51 tests)
  était temporairement cassée pendant quelques minutes en local.

## [2026-08-08] `scripts/*.py` cassent sans `PYTHONPATH` explicite (dont un job CI réel)

- **Contexte** : première exécution de `scripts/demo_bout_en_bout.py` (C21
  Phase 6) sans définir `PYTHONPATH` manuellement au préalable — contrairement
  aux exécutions précédentes de `scripts/ci_train.py`, toujours lancées
  jusqu'ici avec `PYTHONPATH` positionné explicitement dans la commande.
- **Détection** : `ModuleNotFoundError: No module named 'data_pipeline'` dès
  le premier import, alors même que la commande documentée dans `README.md`
  ne mentionne pas de `PYTHONPATH` à définir.
- **Diagnostic** : quand un script est exécuté directement
  (`python scripts/xxx.py`), Python place le **dossier du script**
  (`scripts/`) en tête de `sys.path`, pas la racine du repo — les imports
  absolus (`from data_pipeline...`, `from model...`, `from backend...`)
  échouent donc systématiquement sans configuration additionnelle. Ce bug
  affectait aussi `scripts/ci_train.py`, invoqué tel quel (sans
  `PYTHONPATH`) par `.github/workflows/model-ci.yml` — **le job CI réel
  aurait donc échoué** s'il avait été exécuté sur un vrai runner GitHub
  Actions, alors que `pytest` (qui lit `pythonpath` depuis `pytest.ini`)
  masquait le problème partout ailleurs.
- **Correctif** : ajout, en tête de `scripts/ingest_and_aggregate.py`,
  `scripts/ci_train.py` et `scripts/demo_bout_en_bout.py`, d'un
  `sys.path.insert(0, ...)` pointant explicitement vers la racine du repo,
  avant les imports absolus. Revérifié : les 3 scripts s'exécutent
  maintenant sans `PYTHONPATH` défini.
- **Prévention** : pour tout script destiné à être exécuté directement
  (pas via `pytest` ni `python -m`), toujours vérifier son exécution dans
  un shell "propre" (sans variables d'environnement de développement
  déjà positionnées) avant de le documenter comme commande utilisateur.
- **Impact** : le job `train` de `model-ci.yml` (C13) n'avait, à ce stade,
  jamais réellement été exécuté sur un vrai runner GitHub Actions (le repo
  n'a pas encore été poussé vers GitHub) — corrigé avant toute exécution
  CI réelle, aucun impact utilisateur.

## [2026-08-09] Ingestion non idempotente : ré-exécution après Docker duplique les données brutes

- **Contexte** : WSL2 puis Docker Desktop installés en cours de projet
  (voir résumé de session). Une fois PostgreSQL démarré,
  `scripts/ingest_and_aggregate.py` a été relancé pour obtenir une preuve
  d'exécution réelle de C2/C4/C5 — alors que DuckDB contenait déjà les
  données ingérées lors de la Phase 1 (avant que Docker ne soit
  disponible).
- **Détection** : le script a été interrompu volontairement en cours de
  route (l'ingestion météo complète prend ~1h30-2h et les données météo
  étaient déjà présentes). Une vérification de routine des tables DuckDB
  après interruption a montré `raw_sentinelles` à 113 698 lignes au lieu
  des 56 849 attendues — exactement le double. `raw_urgences_spf`
  présentait aussi ~2 401 lignes dupliquées (répétition partielle d'un
  test antérieur).
- **Diagnostic** : les scripts d'ingestion (`sentinelles.py`,
  `urgences_spf.py`, `calendrier_scolaire.py`, `meteo_france.py`)
  utilisaient un simple `INSERT INTO raw_*` sans vider la table au
  préalable. Ils étaient donc conçus implicitement comme "à exécuter une
  seule fois", alors que rien dans leur signature ni leur documentation ne
  l'indiquait — une ré-exécution (volontaire, comme ici, ou via une
  automatisation planifiée future) duplique silencieusement les données.
  `raw_meteo` n'était pas touchée (l'interruption a eu lieu avant qu'elle
  ne soit re-traitée), ce qui a permis de circonscrire le correctif sans
  perdre le backfill météo déjà réalisé (~1h30-2h de collecte).
- **Correctif** : chaque `ingest()` vide désormais sa propre table (ou,
  pour `meteo_france.py`, uniquement les départements effectivement
  traités par l'appel — un `DELETE` non borné effacerait les autres
  départements d'un backfill antérieur en cas d'exécution partielle, ex.
  CI) avant d'insérer les nouvelles lignes : ré-ingérer une source la
  **rafraîchit** au lieu de l'accumuler. Tables `raw_sentinelles` et
  `raw_urgences_spf` dédupliquées manuellement (conservation des lignes
  correspondant à la dernière ingestion) sans reperdre les données
  météo déjà collectées. Test de non-régression ajouté
  (`data_pipeline/tests/test_ingestion_idempotence.py`) : appeler
  `ingest()` deux fois de suite ne doit pas doubler le nombre de lignes.
- **Prévention** : toute table "brute" alimentée par ingestion doit soit
  documenter explicitement qu'elle est append-only avec une clé
  d'unicité/deduplication en aval, soit être un rafraîchissement complet à
  chaque exécution — jamais un entre-deux implicite. Vérifié que ce
  principe est maintenant respecté dans les 4 scripts.
- **Impact** : aucune donnée erronée exposée aux API (l'agrégation vers
  `indicateur_hebdo` utilise des moyennes, donc les doublons — valeurs
  identiques répétées — n'auraient pas faussé les résultats), mais un
  risque réel de dérive silencieuse du volume de données (et de requêtes
  `COUNT`/`GROUP BY` erronées, pertinent pour les preuves C2) si le bug
  n'avait pas été détecté avant la démonstration des requêtes SQL.

## [2026-08-09] /predict échoue sur la semaine la plus récente (délai de publication Sentinelles)

- **Contexte** : premier test réel de `POST /predict` contre PostgreSQL
  peuplé de données réelles (28 340 lignes, 1984-2026), une fois Docker
  disponible.
- **Détection** : `curl -X POST /predict {"region_code_insee": "53"}`
  renvoyait `422 : Données manquantes ... ['incidence_grippe_S',
  'incidence_grippe_moyenne_mobile_4', 'incidence_ira_S',
  'incidence_gastro_S']` alors que la région a un historique complet.
- **Diagnostic** : `_charger_historique_region` prenait les 6 dernières
  lignes `indicateur_hebdo` par ordre chronologique, sans condition sur la
  complétude. Or la toute dernière semaine ISO présente (2026-S32) n'avait
  que météo/urgences (déjà publiées) mais pas encore l'incidence
  Sentinelles (publiée avec un délai réel de quelques jours à une semaine).
  La "dernière semaine connue" utilisée comme base de calcul des lags
  était donc incomplète — un cas que les tests avec fixtures synthétiques
  "propres" ne pouvaient pas révéler.
- **Correctif** : la requête SQL filtre désormais sur
  `incidence_grippe_sentinelles IS NOT NULL` — la "semaine S" de référence
  est la dernière semaine pour laquelle l'incidence est réellement connue,
  pas la dernière ligne de la table. Test de non-régression ajouté
  (`test_predict_ignore_la_semaine_la_plus_recente_si_incomplete`) avec
  une fixture reproduisant une semaine finale incomplète.
- **Prévention** : pour toute source publiée avec un délai
  variable, ne jamais supposer que "la ligne la plus récente en base" est
  "complète" — filtrer explicitement sur la colonne dont la fraîcheur
  conditionne le calcul, pas sur une colonne de date générique.
- **Impact** : aucune prévision erronée exposée (l'API refusait
  proprement avec un 422 plutôt que de calculer sur des données
  manquantes) ; corrigé avant toute démonstration, aucun impact
  utilisateur réel.

## [2026-08-09] Aucun CORS configuré : le dashboard réel serait bloqué par le navigateur

- **Contexte** : premier `docker compose up` de la stack applicative
  complète (5 services + Postgres + Prometheus + Grafana), tous démarrés
  et `healthy`. Vérification manuelle du frontend réel dans ces
  conditions (au-delà des tests vitest, qui mockent `fetch` et ne
  passent donc jamais par le vrai mécanisme CORS du navigateur).
- **Détection** : `curl -X OPTIONS http://localhost:8000/data/indicateurs
  -H "Origin: http://localhost:3000" ...` renvoyait `405 Method Not
  Allowed` au lieu d'une réponse de pré-vol CORS — confirmant qu'aucune
  requête cross-origin réelle depuis le frontend (servi sur le port 3000)
  vers les API (ports 8000/8001/8002) n'aurait pu aboutir dans un vrai
  navigateur.
- **Diagnostic** : aucune des 3 API FastAPI (`api_data`, `api_predict`,
  `agent`) ne déclarait de `CORSMiddleware`. Les tests d'intégration
  frontend (`frontend/src/**/__tests__`) utilisent un `fetch` mocké côté
  test, qui ne simule pas la politique de même origine du navigateur —
  ce bug ne pouvait donc être détecté que par un test réel en conditions
  de navigateur, jamais par la suite automatisée seule.
- **Correctif** : ajout de `CORSMiddleware` sur les 3 API, whitelist
  explicite des origines réellement utilisées (`localhost:3000`/`:5173`
  et leurs équivalents `127.0.0.1`, pas de wildcard `*`), méthodes et
  en-têtes limités au strict nécessaire (`GET`/`POST`, `X-API-Key`,
  `Content-Type`).
- **Prévention** : les tests automatisés avec `fetch` mocké valident la
  logique de construction des requêtes, pas leur transport réel — un
  passage manuel par `docker compose up` + navigateur (ou au minimum un
  `curl -X OPTIONS` avec en-tête `Origin`) reste nécessaire avant de
  considérer une intégration frontend↔API comme vérifiée de bout en bout.
- **Impact** : le dashboard n'aurait strictement pas fonctionné en usage
  réel (toutes les requêtes `RegionGrid`/`IncidenceChart`/`ForecastPanel`/
  `ChatPanel` auraient échoué silencieusement côté navigateur) jusqu'à ce
  correctif — détecté avant toute démonstration utilisateur, aucun impact
  réel subi.

## [2026-08-10] `/predict` échoue en Docker : DuckDB monté en lecture seule

- **Contexte** : premier clic réel sur "Obtenir la prévision S+1" dans le
  dashboard servi par `docker compose up` (au-delà des tests, qui
  n'exercent pas le volume Docker réel).
- **Détection** : le bouton affichait "Prévision indisponible : Failed to
  fetch" — un message générique de la Fetch API du navigateur qui ne
  distingue pas panne réseau, CORS ou 5xx sans en-têtes CORS. `curl -i -X
  POST http://localhost:8001/predict -H "Origin: http://localhost:3000"`
  a montré un `500 Internal Server Error` **sans en-tête
  `Access-Control-Allow-Origin`** : Starlette n'ajoute pas les en-têtes CORS
  sur une exception non gérée qui remonte jusqu'au gestionnaire d'erreur
  par défaut, donc le navigateur bloque la réponse et `fetch()` lève une
  `TypeError` — d'où le message générique côté frontend.
- **Diagnostic** : `docker logs episcope-api-predict` montrait
  `duckdb.duckdb.IOException: IO Error: Cannot open file
  ".../episcope.duckdb": Read-only file system`. `docker-compose.yml`
  monte `data_pipeline/episcope.duckdb` en lecture seule (`:ro`) dans
  `api_predict` (à raison : plusieurs conteneurs y accèdent en parallèle),
  mais `data_pipeline/db.py::get_duckdb_connection()` ouvrait toujours la
  connexion DuckDB en lecture-écriture (mode par défaut de
  `duckdb.connect()`), y compris pour la requête purement lecture
  `calendrier_part_academies_en_vacances()` appelée par `/predict`.
- **Correctif** : `get_duckdb_connection(read_only: bool = False)` accepte
  désormais un paramètre explicite ; `calendrier_part_academies_en_vacances`
  (la seule fonction appelée depuis un conteneur avec le fichier monté
  `:ro`) l'ouvre en `read_only=True`, ce que DuckDB autorise en accès
  concurrent multi-lecteurs.
- **Prévention** : les tests unitaires de `/predict` utilisent un DuckDB
  local en lecture-écriture (pas de volume Docker `:ro`) — comme pour
  l'incident CORS ci-dessus, ce bug ne pouvait être détecté que par un
  test réel en conditions Docker (`docker compose up --build` + clic
  manuel), pas par la suite pytest seule.
- **Impact** : `/predict` était totalement inutilisable en déploiement
  Docker réel (mais fonctionnel en local hors conteneur, d'où l'absence de
  détection avant ce test manuel) — détecté et corrigé avant toute
  démonstration, aucun impact réel subi.

## [2026-08-10] `/data/indicateurs` renvoie les données de 1984 au lieu des plus récentes

- **Contexte** : utilisation manuelle du dashboard et de l'assistant
  conversationnel une fois `/predict` corrigé (incident précédent) — le
  graphique d'incidence affichait des semaines "S44/1984 … S51/1984", et
  l'agent répondait "L'incidence a augmenté... passant de 0 à 24 cas"
  toujours sur des semaines de 1984, malgré des questions portant
  explicitement sur "cette semaine" ou "les 4 dernières semaines".
- **Détection** : signalé directement par un test manuel de l'assistant
  ("c'est normal ?") — pas une donnée factice : le Réseau Sentinelles
  fournit réellement un historique remontant à 1984 (cf. `INCIDENTS.md`
  entrées C2, 28 340 lignes 1984-2026), donc la première page d'un tri
  ascendant renvoie légitimement les toutes premières semaines connues.
- **Diagnostic** : `backend/api_data/main.py::lister_indicateurs` triait
  `ORDER BY annee, numero_semaine_iso, region.code_insee` (ordre croissant,
  donc le plus ancien en premier) et paginait dessus — `page=1` renvoyait
  systématiquement les semaines les plus anciennes de tout l'historique
  plutôt que les plus récentes. Le frontend (`IncidenceChart`, page 1,
  8 lignes) et l'outil `get_incidence` de l'agent (page 1, 4 lignes, dont
  le docstring disait pourtant "dernières valeurs connues") appelaient
  tous les deux cette route avec `page=1` en attendant l'inverse.
- **Correctif** : tri inversé (`.desc()` sur année et semaine ISO) — `page=1`
  renvoie désormais les semaines les plus récentes en premier, conforme à
  l'attente des deux appelants. `IncidenceChart` réordonne le tableau reçu
  (`.reverse()`) pour reconstituer l'ordre chronologique attendu par une
  courbe temporelle (le plus ancien à gauche).
- **Prévention** : `test_pagination_decoupe_correctement_les_resultats`
  vérifiait la découpe en pages mais pas leur ordre — n'aurait pas
  détecté un tri inversé par erreur. Limite assumée pour l'instant (pas de
  nouveau test d'ordre ajouté dans l'immédiat).
- **Impact** : le dashboard et l'assistant affichaient des données
  cohérentes en apparence (chiffres réels, pas inventés) mais
  systématiquement hors-sujet par rapport à "l'actualité" attendue par un
  utilisateur — silencieux (aucune erreur, aucun log), n'aurait pu être
  détecté que par une relecture attentive des dates affichées. Corrigé
  avant toute démonstration finale.
