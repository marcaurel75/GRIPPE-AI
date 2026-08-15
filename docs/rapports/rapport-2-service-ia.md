# Rapport 2 — Installation et configuration du service d'IA préconisé

**Certification RNCP37827 — Développeur·euse en intelligence artificielle**
**Candidat :** Joesph Brou · **Projet :** ÉpiScope · **Soutenance :** 20/08/2026 (15 min)
**Compétence principale couverte :** C7 (identifier un service IA adapté au besoin)

---

## 1. Objectif

ÉpiScope repose sur deux briques d'intelligence artificielle distinctes :
un modèle de prévision **entraîné par nous** (XGBoost, couvert par les
rapports 1 et 3), et un **service LLM préexistant** qui orchestre un agent
conversationnel — objet de ce rapport. Ce document explique comment le
service IA a été choisi, puis installé et configuré dans l'application.

## 2. Choix du service IA (C7)

Le choix s'est fait par comparaison documentée dans `docs/choix-llm.md`,
sur 6 critères pondérés par les besoins réels du projet :

| Critère | Pourquoi il compte ici |
|---|---|
| Appel d'outils (tool calling) fiable | L'agent route vers `get_incidence`, `get_forecast`, `search_advice` — un modèle qui invente des arguments casse le garde-fou anti-hallucination |
| Suivi d'instructions strict | Le prompt système ("ne réponds qu'à partir des outils") doit tenir même face à une formulation ambiguë |
| Qualité en français | Utilisateurs cibles francophones (ARS, hôpitaux), vocabulaire épidémiologique |
| Résidence des données / posture RGPD | Secteur santé publique, même sans donnée personnelle transmise |
| Coût et latence | Usage interne, réponses quasi temps réel attendues |
| Intégration LangChain/LangGraph | Imposée par la contrainte de stack du projet |

Quatre familles de services ont été comparées : **Anthropic Claude**,
**OpenAI GPT-4o/4.1**, **Mistral Large/Small**, et un **modèle open-weight
auto-hébergé** (Llama 3 via Ollama). Résumé :

| Service | Appel d'outils | Résidence | Intégration LangChain |
|---|---|---|---|
| Anthropic Claude | Excellent, function calling natif fiable | US, pas de garantie UE standard | Mature (`langchain-anthropic`) |
| OpenAI GPT-4o | Excellent | US, résidence UE seulement en offre entreprise | Mature (`langchain-openai`) |
| Mistral Large | Bon, moins éprouvé en usage agentique complexe | **France/UE** (atout net pour la santé publique française) | Correcte (`langchain-mistralai`) |
| Open-weight auto-hébergé | Variable sans fine-tuning | Totale (on-premise) | Demande plus d'ops |

**Retenu : Anthropic Claude (famille Sonnet)**, pour la fiabilité de
l'appel d'outils (critère le plus déterminant, tout le garde-fou
anti-hallucination en dépend), le suivi d'instructions strict, et
l'intégration mature avec LangChain/LangGraph.

**Limite assumée et documentée** : Claude n'offre pas de résidence de
données garantie en UE, contrairement à Mistral. Ce compromis est jugé
acceptable car **aucune donnée personnelle n'est transmise au LLM**
(seuls des agrégats publics et la question de l'utilisateur transitent) —
voir `docs/rgpd.md` §6. Pour une mise en production réelle en contexte
hospitalier avec des échanges plus sensibles, Mistral serait le choix de
repli à documenter en priorité.

## 3. Installation

### 3.1 Dépendances

```
langgraph==1.2.10
langchain-core==1.5.3
langchain-anthropic==1.5.4
langgraph-checkpoint-sqlite==3.1.1
```

`langchain-anthropic` fournit le client `ChatAnthropic`, compatible avec
l'interface LangChain standard (`bind_tools`, `invoke`) utilisée par
`backend/agent/agent.py`.

### 3.2 Obtention et sécurisation de la clé API

1. Création d'un compte sur `console.anthropic.com` et génération d'une clé
   API.
2. **Incident réel rencontré à la première utilisation** : le premier appel
   a échoué avec `anthropic.BadRequestError: ... Your credit balance is too
   low` — l'API Anthropic est facturée à la consommation, distincte d'un
   abonnement Claude.ai. Correctif : crédit ajouté sur la console
   (Plans & Billing), aucune action côté code. Un point de vigilance à
   anticiper avant toute démonstration ou déploiement.
3. La clé est transmise via la variable d'environnement `LLM_API_KEY`,
   renseignée dans un fichier `.env` local (jamais commité — voir
   `.env.example` et `.gitignore`) :

![Extrait de .env.example](screenshots/r2_env.png)

## 4. Configuration (C7, mise en œuvre)

`backend/agent/config.py` centralise le paramétrage du service, lu depuis
l'environnement (réutilise le même mécanisme `_env()` que
`data_pipeline/config.py`) :

![Extrait de backend/agent/config.py](screenshots/r2_config.png)

**Température basse (0.1)** : choix délibéré pour privilégier la fidélité
aux données fournies par les outils plutôt que la créativité — cohérent
avec le garde-fou anti-hallucination du prompt système (rapport 3).

La construction du client est isolée dans `construire_llm()`
(`backend/agent/agent.py`) : lève une erreur explicite si `LLM_PROVIDER`
n'est pas supporté, ou si `LLM_API_KEY` est absent — ce qui permet à l'API
de dégrader proprement (`/health` renvoie `llm_configure: false`, `/agent/chat`
renvoie `503` plutôt qu'une erreur 500 non explicite) si le service n'est
pas configuré.

![Extrait de backend/agent/agent.py — construire_llm() et /health](screenshots/r2_construire_llm.png)

### 4.1 Configuration du service dans Docker

Le service `agent` (`docker-compose.yml`) reçoit ses variables via
`env_file: .env` et surcharge les URLs des deux autres API pour utiliser
les noms de service internes au réseau Docker plutôt que `localhost` :

```yaml
agent:
  environment:
    API_DATA_URL: http://api_data:8000
    API_PREDICT_URL: http://api_predict:8001
    HF_HUB_OFFLINE: "1"   # voir §4.2
```

### 4.2 Second service IA à installer : les embeddings (RAG)

Le service LLM ne fournissant pas d'API d'embeddings chez Anthropic,
l'agent utilise un **second service IA installé localement** pour le RAG
(recherche de fiches de prévention) : `fastembed`, un modèle ONNX
multilingue (`paraphrase-multilingual-MiniLM-L12-v2`) exécuté en local,
sans clé API ni appel réseau à l'inférence.

Installation : le modèle est **pré-téléchargé au build de l'image Docker**
(`docker/backend.Dockerfile`), pas au démarrage du conteneur — évite tout
appel réseau (et toute latence de démarrage variable) une fois le service
lancé. `HF_HUB_OFFLINE=1` interdit explicitement à `huggingface_hub` de
vérifier la fraîcheur du cache local au démarrage, un comportement qui
pouvait ralentir significativement le démarrage du conteneur si le réseau
était lent.

## 5. Vérification de l'installation

```bash
docker compose up -d --build agent
curl http://localhost:8002/health
# {"statut":"ok","llm_configure":true}
```

`/health` tente de construire (ou récupérer) le client LLM sans l'appeler
réellement — vérifie que la configuration est valide (clé présente,
fournisseur supporté) sans coût ni latence réseau. Un premier appel réel
complet (question → réponse) est démontré dans le rapport 3.

## 6. Bilan

| Étape | Résultat |
|---|---|
| Comparatif documenté | 4 services évalués sur 6 critères, choix justifié par écrit (`docs/choix-llm.md`) |
| Installation | `langchain-anthropic` + `langgraph`, clé API sécurisée hors dépôt git |
| Configuration | `backend/agent/config.py`, variables d'environnement Docker, dégradation propre si mal configuré |
| Second service IA (embeddings RAG) | `fastembed` local, pré-téléchargé au build, aucun appel réseau à l'inférence |
| Vérification | `/health` réel confirmant `llm_configure: true` |
| Incident réel documenté | Crédit API insuffisant au premier appel, résolu sans impact sur le code |
