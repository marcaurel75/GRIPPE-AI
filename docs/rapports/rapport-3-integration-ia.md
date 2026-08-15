# Rapport 3 — Intégration des modèles et services d'intelligence artificielle

**Certification RNCP37827 — Développeur·euse en intelligence artificielle**
**Candidat :** Joesph Brou · **Projet :** ÉpiScope · **Soutenance :** 20/08/2026 (20 min, dont démonstration)
**Compétences couvertes :** C8, C9, C10, C11, C12, C13 (BC02 — Intelligence artificielle)

---

## 1. Objectif

ÉpiScope intègre **deux briques IA strictement séparées**, qui ne doivent
jamais être confondues (`docs/architecture.md` §2) :

| | Brique 1 — Modèle prédictif | Brique 2 — Agent conversationnel |
|---|---|---|
| Nature | Modèle de série temporelle **entraîné par nous** | LLM **préexistant**, orchestré |
| Technique | XGBoost, features météo + calendrier + dynamique récente | LangChain + LangGraph, agent à états, RAG |
| Exposition | `POST /predict` | `POST /agent/chat`, appelle `/predict` comme un outil |
| Compétences | C9, C11, C12, C13 | C7, C8, C10 |

L'agent ne fait **jamais** de prévision lui-même : il appelle `/predict`
comme un outil (`get_forecast`) et reformule le résultat. Cette frontière
est le garde-fou anti-hallucination central du projet.

## 2. Brique 1 — Intégration du modèle de prévision

### 2.1 Feature engineering anti-fuite (C12)

`model/model.py::build_feature_table` construit, pour chaque (région,
semaine S), les features de dynamique récente (incidence S, S-1, S-2, S-3,
moyenne mobile 4 semaines) et la cible (incidence de S+1). Point de
vigilance central : au moment de la prévision, la météo et l'incidence de
S+1 ne sont **pas encore connues** — seules les valeurs de S et avant sont
utilisables. Le calendrier scolaire de S+1 fait exception : il est **connu
à l'avance** (publié plusieurs mois avant), donc légitimement utilisable
comme feature de la semaine cible.

Garde-fou testé structurellement (`model/tests/test_features.py`) :
`CIBLE not in COLONNES_FEATURES`, cohérence des lags vérifiée sur données
synthétiques à valeurs connues.

![Extrait de model/model.py — build_feature_table](screenshots/r3_features.png)

### 2.2 Entraînement et registre (C9, C13)

- **Split strictement temporel** (jamais aléatoire) : les semaines les plus
  récentes vont systématiquement au test — un split aléatoire laisserait
  fuiter des semaines futures dans l'entraînement.
- **XGBoost** (`XGBRegressor`, 300 arbres, profondeur 4).
- **Gate de non-régression** : une version n'est promue en production que
  si elle (a) bat la baseline naïve de persistance sur le jeu de test, et
  (b) ne dégrade pas de plus de 5 % le RMSE de test de la version
  actuellement en production. Une version qui échoue reste enregistrée
  (traçabilité) mais hors production.
- **Registre local versionné** (`model/artifacts/registry.json`) : chaque
  entraînement produit une version horodatée, avec artefact (`.joblib`) et
  métadonnées complètes (métriques, période train/test, commit git).

**Résultat réel** : entraîné sur les 30 066 lignes agrégées de la Phase 1,
promu `v20260808131003`, servi réellement en production.

### 2.3 API `/predict` (C9)

`backend/api_predict/main.py` : charge l'historique récent d'une région
(6 dernières semaines avec incidence connue), construit le vecteur de
features, appelle le modèle, calcule un intervalle de confiance
(±1,64 × RMSE de test), et **persiste** la prévision dans la table
`Prevision` (upsert, idempotent). Testé par 8 tests pytest (auth, région
inconnue, historique insuffisant, absence de modèle en production,
succès, idempotence) et **exécuté réellement** contre PostgreSQL :
prévision Bretagne 2026-S32 = 34,0 [25,4–42,6].

### 2.4 Tests et CI/CD (C12, C13)

- `model/tests/` : 15 tests pytest (anti-fuite, split temporel non
  aléatoire et reproductible, gate de non-régression testé dans les deux
  sens, qualité des données synthétiques).
- `.github/workflows/model-ci.yml` : job `test` (aucun réseau) + job
  `train` (ingestion à périmètre réduit + entraînement réel via
  `scripts/ci_train.py`), exécuté et validé en local.

### 2.5 Monitoring du modèle (C11)

`monitoring/drift_report.py` (Evidently) compare une période de référence
à une période courante (data drift + performance de régression), génère un
rapport HTML et un résumé JSON. Un **scénario de dérive réel** a été
exécuté (`monitoring/scenario_derive_episode_atypique.py`) : simulation
d'une épidémie précoce (pic hivernal réel décalé à mi-octobre). Résultat :
dérive détectée sur **50 % des features** (13/26), RMSE de **397,4** contre
~11 en conditions normales — preuve que le monitoring détecte correctement
un modèle hors de son domaine d'entraînement.

## 3. Brique 2 — Intégration de l'agent conversationnel

### 3.1 Architecture : agent à appel d'outils natif (C8)

`backend/agent/agent.py` (fichier unique : état, graphe, construction du
LLM, cache) construit un cycle LangGraph à 2 nœuds :

```
START → chatbot (LLM + 3 outils liés) ⇄ tools (ToolNode, exécute les appels)
```

![Extrait de backend/agent/agent.py — build_agent()](screenshots/r3_build_agent.png)

Le LLM décide **lui-même**, à chaque tour, s'il appelle un outil (et
lequel, avec quels arguments) ou s'il répond directement — aucune
classification d'intention ni routage écrit en Python en amont. L'état du
graphe est un `MessagesState` standard, sans champ additionnel :
`reponse_finale()`/`routage_log()` relisent l'historique de messages
**après coup** pour en tirer le texte de réponse et le journal de
traçabilité — l'agent a déjà agi avant que ces fonctions n'observent le
résultat.

**Évolution de conception documentée.** Une première version (v1)
classait l'intention via un prompt séparé, avec certaines réponses (refus
hors-périmètre, clarification) écrites en dur en Python. Retravaillée
suite à un retour direct sur la conception : *« l'agent doit générer les
réponses lui-même, on ne doit jamais décider à sa place »*. Bénéfice
collatéral réel : la v1 ne pouvait pas exprimer « données ET prévision »
dans la même requête (taxonomie fixe) ; la v2 le fait naturellement (le
LLM appelle les deux outils dans le même tour — voir démonstration §5).

### 3.2 Outils (C8, C10)

`backend/agent/tools.py` déclare 3 outils LangChain (`@tool`) :

| Outil | Appelle | Rôle |
|---|---|---|
| `get_incidence` | `GET /data/indicateurs` | Chiffres **observés** |
| `get_forecast` | `POST /predict` | **Prévision** du modèle (Brique 1) |
| `search_advice` | RAG local | Conseils de prévention |

La validation du code région est **structurelle** (dans l'outil, qui lève
une erreur explicite renvoyée au LLM) plutôt que pré-filtrée en amont — le
LLM reste libre de réessayer ou de demander une clarification.
`ToolNode(OUTILS, handle_tool_errors=True)` garantit qu'un outil en échec
(région invalide, API indisponible) revient au LLM sous forme de message
d'erreur, sans jamais faire planter le graphe.

![Extrait de backend/agent/tools.py — outil get_forecast](screenshots/r3_tools.png)

### 3.3 RAG (C8)

`backend/agent/rag/retriever.py` : Chroma en mémoire (corpus petit et
statique, ré-embarqué à chaque démarrage — plus sûr qu'un index persistant
à resynchroniser), embeddings locaux via `fastembed` (voir rapport 2). 4
fiches réelles de prévention (Ameli.fr, Santé publique France), découpées
en sections indexables individuellement.

### 3.4 Prompt anti-hallucination (C8)

`backend/agent/prompts.py` : le LLM est un « aiguilleur, pas une source de
savoir » — il ne répond jamais de mémoire sur des chiffres, distingue
toujours observation (`get_incidence`) et prévision (`get_forecast`),
refuse poliment le hors-périmètre, et **pose une question de clarification**
plutôt que de deviner un paramètre manquant (ex. région non précisée).

### 3.5 API `/agent/chat` (C10)

`backend/agent/main.py` expose l'agent, dérive a posteriori une
`intention` et une `region_code_insee` (traçabilité, ne pilote rien),
gère la mémoire multi-tours via `conversation_id` (checkpointer
`SqliteSaver`, persistant sur disque).

### 3.6 Tests (C8)

13 tests pytest avec un **LLM factice** (`FakeLLM`, réponses
préconfigurées, vrais objets `AIMessage`) : réponse directe sans outil,
appel d'un ou plusieurs outils dans le même tour, validation structurelle
du code région, résilience à un outil en échec réseau, mémoire multi-tours.

## 4. Incidents réels rencontrés sur cette brique

- **Crédit API insuffisant** au premier appel réel (voir rapport 2).
- **JSON entouré de balises markdown** par Claude lors du premier appel
  réel de la v1 (classification d'intention) — corrigé par un nettoyage
  avant parsing ; ce bug a disparu avec la v2 (le tool-calling est géré
  nativement par l'API Anthropic, plus de parsing JSON manuel).
- **Test `/predict` faussement positif** : un test lisait le vrai registre
  local (déjà peuplé par les entraînements réels de la Phase 2) au lieu
  d'un registre isolé — corrigé par l'ajout du fixture `registre_temporaire`
  manquant.

## 5. Démonstration (prévue en séance, ~10 min)

1. **`docker compose up -d`** — les 7 services démarrent (Postgres, 3 API,
   frontend, Prometheus, Grafana), tous `healthy`.
2. **`GET /predict` réel** — `curl -X POST http://localhost:8001/predict`
   pour une région, montrer la réponse (valeur + intervalle de confiance +
   version du modèle) et la ligne persistée en base.
3. **`POST /agent/chat` réel**, 2 scénarios :
   - *« Comment se faire vacciner contre la grippe ? »* → l'agent appelle
     seul `search_advice`, répond fidèlement aux fiches réelles.
   - *« Quelle est l'incidence de la grippe en Bretagne cette semaine et
     quelle est la prévision pour la semaine prochaine ? »* → l'agent
     appelle `get_incidence` **et** `get_forecast` dans le même tour,
     distingue explicitement observation et prévision dans sa réponse.
4. **Journal de routage** — montrer, pour chaque réponse, la trace
   `chatbot → tools → chatbot` exposée par l'API et affichée dans le
   frontend (`ChatPanel`).
5. **Rapport de dérive** (`monitoring/rapports/episode_atypique_*.html`) —
   montrer la détection de dérive et la dégradation de RMSE sur le
   scénario d'épidémie précoce.

## 6. Bilan

| # | Compétence | Preuve principale |
|---|---|---|
| C8 | Paramétrer le service IA | Agent à tool-calling natif, prompt anti-hallucination, RAG, 13 tests |
| C9 | API du modèle NOUS | `/predict`, 8 tests + exécution réelle contre PostgreSQL |
| C10 | Intégrer l'API IA dans l'app | `/agent/chat` + composants frontend, testé en HTTP réel |
| C11 | Monitorer le modèle | Evidently, scénario de dérive réel (RMSE ×36) |
| C12 | Tests automatisés du modèle | 15 tests (anti-fuite, split, gate, qualité) |
| C13 | CI/CD du modèle | `model-ci.yml`, entraînement réel + promotion validés |
