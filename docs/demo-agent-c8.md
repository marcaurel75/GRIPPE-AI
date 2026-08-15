# Démonstration réelle de l'agent (C8)

Ce document capture des exécutions **réelles** de l'agent
(`backend/agent/agent.py`), API Anthropic Claude réellement appelée (voir
`docs/choix-llm.md`, C7), via `POST /agent/chat` sur le conteneur `agent`
(`docker compose up`), le 2026-08-10.

## Architecture (v2) — agent à appel d'outils natif

La première version (documentée plus bas, "v1", conservée pour l'historique)
classait l'intention de l'utilisateur via un prompt séparé, puis un routeur
Python décidait quels outils appeler et générait certaines réponses
(refus hors-périmètre, question de clarification) directement en code —
retour utilisateur : c'était trop de décisions prises "à la place" du LLM.

L'agent a été récrit en agent à appel d'outils natif (LangGraph), **puis
consolidé le 2026-08-11 en un seul fichier** `backend/agent/agent.py` (état,
graphe, construction du LLM, cache process-wide, CLI — plus de fichier
`graph.py` séparé) : un seul cycle `chatbot` (LLM + 3 outils liés via
tool-calling, `backend/agent/tools.py`) ↔ `tools`
(`langgraph.prebuilt.ToolNode`/`tools_condition`, exécute les appels
demandés). Le LLM décide **lui-même**, à chaque tour, s'il appelle un outil
(et lequel, avec quels arguments) ou s'il répond — Python n'écrit plus
aucun texte de réponse à sa place et ne pré-filtre plus les intentions. La
seule logique Python restante est structurelle : validation du code région
dans l'outil lui-même (l'erreur est renvoyée au LLM, qui décide comment
réagir). Mémoire multi-tours via `SqliteSaver` (persistée sur disque,
survit à un redémarrage du conteneur) plutôt que `MemorySaver`.

Les traces de routage ci-dessous datent du 2026-08-10, avant le
renommage du nœud `agent` en `chatbot` — conservées telles quelles (jamais
de réécriture a posteriori d'une exécution réelle), seul le libellé du
nœud a changé depuis.

## Scénario 1 — Conseil de prévention (RAG réel + LLM réel)

**Question :** « Comment se faire vacciner contre la grippe ? »

Le LLM décide seul d'appeler `search_advice` :

```
agent:appel_outils {outils: [search_advice]}
tools:search_advice_ok {args: {requete: "vaccination grippe comment se faire vacciner"}}
agent:reponse_finale
```

Réponse (extrait, fidèle aux fiches SPF/Ameli réellement récupérées) :

> D'après les fiches officielles de prévention (Ameli, Santé publique
> France)... **Pour qui ?** La vaccination est particulièrement recommandée
> pour les personnes fragiles... **Fréquence** Il faut se faire vacciner
> chaque année... Pour connaître les modalités concrètes (où se faire
> vacciner, prise en charge, etc.), je vous invite à consulter votre
> médecin traitant, votre pharmacien ou le site ameli.fr.

`intention` dérivée a posteriori (traçabilité uniquement, cf.
`backend/agent/main.py::_deriver_intention_et_region`) : `conseil`.

## Scénario 2 — Question hors périmètre

**Question :** « Quelle est la capitale de l'Australie ? »

Le LLM ne demande aucun outil et refuse directement — aucune chaîne de
refus fournie par Python :

```
agent:reponse_finale
```

> Cette question sort du périmètre d'ÉpiScope. Je suis spécialisé
> uniquement sur la grippe saisonnière en France métropolitaine et je peux
> vous aider avec : les chiffres d'incidence observés... les prévisions...
> les conseils officiels de prévention et vaccination. Puis-je vous aider
> sur un sujet lié à la grippe saisonnière en France ?

## Scénario 3 — Prévision sans région : clarification décidée par le LLM

**Question :** « Quelle sera la prévision la semaine prochaine ? »

Aucun outil n'est appelable sans région ; le LLM le comprend seul et pose
la question à l'utilisateur — la question de clarification n'est plus une
chaîne Python de repli, elle est entièrement générée par le LLM :

```
agent:reponse_finale
```

> Je ne peux pas répondre à votre question car vous n'avez pas précisé
> quelle région française vous intéresse. Pour obtenir une prévision
> d'incidence de la grippe pour la semaine prochaine (S+1), j'ai besoin de
> connaître la région concernée... Pourriez-vous préciser la région qui
> vous intéresse ?

## Scénario 4 — Données ET prévision en un seul tour (impossible en v1)

**Question :** « Quelle est l'incidence de la grippe en Bretagne cette
semaine et quelle est la prévision pour la semaine prochaine ? »

L'ancienne taxonomie d'intentions fixe (v1) ne permettait pas de combiner
"données observées" et "prévision" dans la même requête (limite notée mais
non corrigée à l'époque). Avec l'appel d'outils natif, le LLM appelle
directement les deux outils dans le même tour :

```
agent:appel_outils {outils: [get_incidence, get_forecast]}
tools:get_incidence_ok {args: {region_code_insee: "53"}}
tools:get_forecast_ok {args: {region_code_insee: "53"}}
agent:reponse_finale
```

Réponse (chiffres réels, `/data` et `/predict` réellement démarrés) :

> **Bretagne – Incidence de la grippe**
> **Semaine actuelle (S31, du 27 juillet au 2 août 2026) – OBSERVATION :**
> Incidence grippe (Réseau Sentinelles) : 29 cas pour 100 000 habitants...
> **Semaine prochaine (S32) – PRÉVISION du modèle ÉpiScope :** Incidence
> grippe prévue : 34 cas pour 100 000 habitants. Intervalle de confiance à
> 95 % : [25 – 43]. ⚠️ La prévision est une estimation statistique par
> nature incertaine...

La réponse distingue explicitement observation et prévision, comme l'exige
le prompt système — garde-fou anti-hallucination toujours en place, mais
appliqué à un agent qui décide seul de sa stratégie d'appel d'outils.

## Reproduire

```bash
docker compose up -d --build agent
curl -X POST http://localhost:8002/agent/chat \
  -H "Content-Type: application/json" -H "X-API-Key: <API_SECRET_KEY>" \
  -d '{"question": "Comment se faire vacciner contre la grippe ?"}'
# ou, sans passer par Docker/l'API :
python -m backend.agent.agent "Comment se faire vacciner contre la grippe ?"
```

Nécessite `LLM_API_KEY` dans `.env` (voir `.env.example`) et, pour les
scénarios impliquant des chiffres, `/data`/`/predict` démarrées.

---

## Historique — v1 (routage par classification, remplacée le 2026-08-10)

Les 5 scénarios ci-dessous ont été exécutés avec la première version de
l'agent (`classify_intent → clarify | fetch_data → retrieve_advice →
generate_answer`, routage et certaines réponses écrits en Python),
remplacée par l'architecture à appel d'outils natif décrite plus haut suite
à un retour direct sur la conception : "l'agent doit générer les réponses
lui-même dans chaque nœud, on ne doit jamais décider à sa place". Conservé
pour tracer l'évolution de la conception, pas comme description du
comportement actuel.

- **Conseil de prévention** — intention classifiée `conseil`, RAG réel (3
  sections), réponse fidèle aux fiches fournies.
- **Données région, API indisponible** — intention `donnees`, région `53`
  extraite du texte libre, `get_incidence` en échec (`ConnectionError`),
  réponse : refus explicite d'inventer un chiffre.
- **Question hors périmètre** — intention `hors_perimetre`, réponse de
  refus **codée en dur en Python**, `generate_answer` court-circuité (pas
  d'appel LLM) — un des points corrigés par la v2.
- **Prévision sans région** — `clarification_necessaire = true`, message de
  clarification **par défaut écrit en Python** si le LLM n'en fournissait
  pas — un autre point corrigé par la v2.
- **Données + prévision, 2026-08-09 (post-Docker)** — intention `prevision`
  uniquement (la taxonomie fixe ne pouvait pas exprimer "données ET
  prévision" dans la même requête) — limite corrigée par la v2 (scénario 4
  ci-dessus).

Deux bugs réels avaient été détectés et corrigés pendant la première
exécution réelle de la v1 (voir `INCIDENTS.md`) : crédit API insuffisant,
puis réponse JSON de classification entourée de balises markdown par
Claude — ce dernier bug disparaît avec la v2 (plus de parsing JSON manuel
de la classification, le tool-calling est géré nativement par l'API
Anthropic).
