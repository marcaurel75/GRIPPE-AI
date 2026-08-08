# Choix du service LLM (C7)

Ce document compare les services LLM candidats pour la Brique 2
(agent conversationnel, cf. [docs/architecture.md](architecture.md) §2) et
justifie le choix retenu. Rappel du périmètre : le LLM n'effectue **aucun
calcul de prévision** (rôle de la Brique 1, notre modèle XGBoost) — il
oriente, explique en langage naturel les chiffres renvoyés par `/data` et
`/predict`, et recherche des conseils de prévention par RAG.

## 1. Critères de sélection

| Critère | Pourquoi il compte ici |
|---|---|
| Appel d'outils (tool use / function calling) fiable | L'agent LangGraph route vers `get_incidence`, `get_forecast`, `search_advice` — un modèle qui invente des arguments d'outils ou hallucine un appel non nécessaire casse le garde-fou anti-hallucination |
| Suivi d'instructions strict (system prompt) | Le garde-fou « répondre uniquement à partir des chiffres/documents fournis, sinon dire qu'on ne sait pas » doit être respecté même sous formulation ambiguë de l'utilisateur |
| Qualité en français | Utilisateurs cibles (ARS / groupement hospitalier) francophones, vocabulaire épidémiologique |
| Résidence des données / posture RGPD | Commanditaire du secteur santé publique — même si aucune donnée personnelle n'est envoyée au LLM (cf. `docs/rgpd.md` §6), la sensibilité du contexte justifie d'évaluer ce critère |
| Coût et latence | Usage interne, volumétrie modeste, mais réponses en quasi temps réel attendues dans le dashboard |
| Intégration LangChain/LangGraph | Le projet impose LangChain + LangGraph (cf. contrainte de stack) |

## 2. Services comparés

| Service | Appel d'outils | Français | Résidence des données | Coût (ordre de grandeur) | Intégration LangChain |
|---|---|---|---|---|---|
| **Anthropic Claude** (Sonnet) | Excellent, function calling natif et fiable, peu d'hallucination d'appel | Très bon | US (Anthropic), pas de garantie de résidence UE sur l'offre standard | Compétitif au niveau "Sonnet" | Officielle, mature (`langchain-anthropic`) |
| **OpenAI GPT-4o / GPT-4.1** | Excellent, function calling natif, écosystème très documenté | Très bon | US (OpenAI), option "data residency" EU sur offres entreprise seulement | Comparable à Claude Sonnet | Officielle, très mature (`langchain-openai`) |
| **Mistral (Mistral Large / Small)** | Bon, function calling supporté, moins éprouvé en usage agentique complexe que les deux précédents | Excellent (éditeur français) | France/UE (Mistral AI, société française) — atout net pour un commanditaire de santé publique française | Moins cher que Claude/GPT sur les gammes équivalentes | Officielle (`langchain-mistralai`), correcte |
| **Modèle open-weight auto-hébergé** (ex. Llama 3, via Ollama) | Variable, function calling moins fiable sans fine-tuning dédié | Correct à bon selon le modèle | Totale (hébergement local/on-premise) | Coût d'infrastructure au lieu d'un coût à l'appel | Supportée mais demande plus d'intégration/ops |

## 3. Choix retenu : Anthropic Claude

**Anthropic Claude** (famille Sonnet) est retenu pour ce projet, pour les
raisons suivantes :

1. **Fiabilité de l'appel d'outils** : c'est le critère le plus déterminant
   ici, car l'intégralité du garde-fou anti-hallucination (Phase 3, C8)
   repose sur le fait que l'agent n'invente jamais un chiffre et passe
   systématiquement par `get_incidence` / `get_forecast` avant de répondre.
   Claude a un comportement particulièrement discipliné sur ce point,
   corroboré par l'usage de l'environnement de développement de ce projet
   (Claude Code).
2. **Suivi d'instructions strict**, nécessaire pour faire respecter le
   prompt système anti-hallucination même face à des questions formulées de
   façon insistante ou ambiguë par l'utilisateur.
3. **Intégration mature avec LangChain/LangGraph** (`langchain-anthropic`),
   conforme à la contrainte de stack du projet.

**Limite assumée** : contrairement à Mistral, Claude n'offre pas de
résidence des données garantie en France/UE sur l'offre standard. Ce
compromis est jugé acceptable ici car **aucune donnée personnelle n'est
transmise au LLM** (cf. `docs/rgpd.md` §6) — seuls des agrégats publics et
la question de l'utilisateur (à formuler sans donnée personnelle, consigne
à intégrer au prompt système) transitent par l'API. Pour une mise en
production réelle dans un contexte hospitalier avec des échanges plus
sensibles, **Mistral serait le choix de repli à documenter en priorité**
(résidence France/UE), au prix d'une fiabilité d'appel d'outils légèrement
moins éprouvée à ce jour.

## 4. Modalités d'appel (C8, mise en œuvre)

- Bibliothèque : `langchain-anthropic` + `langgraph` (orchestration de
  l'agent à états, cf. `backend/agent/`).
- Authentification : clé API transmise via la variable d'environnement
  `LLM_API_KEY` (voir `.env.example`), jamais commitée.
- Le choix du modèle exact (ex. `claude-sonnet-...`) et les paramètres
  (température basse pour limiter la créativité/hallucination, budget de
  tokens) sont documentés dans `backend/agent/config.py`.

## 5. Compétences couvertes

C7 (ce document). La mise en œuvre technique (paramétrage réel du service,
prompt système, logs de routage) est couverte par C8 — voir
`backend/agent/`.
