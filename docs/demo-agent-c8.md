# Démonstration réelle de l'agent (C8)

Ce document capture 4 exécutions **réelles** de l'agent (`backend/agent/agent.py`),
avec l'API Anthropic Claude réellement appelée (voir `docs/choix-llm.md`
pour le choix du fournisseur, C7), exécutées le 2026-08-08. Les API `/data`
et `/predict` n'étaient pas démarrées au moment du test (PostgreSQL
indisponible, voir `INCIDENTS.md`) : le scénario 2 démontre volontairement
la dégradation propre de l'agent dans ce cas (aucune donnée inventée).

Deux bugs réels ont été détectés et corrigés pendant cette première
exécution réelle (voir `INCIDENTS.md`) : crédit API insuffisant, puis
réponse JSON de classification entourée de balises markdown par Claude.

## Scénario 1 — Conseil de prévention (RAG réel + LLM réel)

**Question :** « Comment se faire vacciner contre la grippe et quels sont
les gestes barrières à adopter ? »

- Intention classifiée : `conseil`
- `retrieve_advice` : 3 sections récupérées du corpus RAG réel (SPF/Ameli)
- Réponse générée fidèle aux fiches fournies, mentionne explicitement les
  limites de ce qu'elle sait ("Je ne dispose pas... des informations
  détaillées sur les lieux de vaccination") plutôt que d'inventer

Routage : `classify_intent(conseil) → fetch_data(aucun_outil_necessaire) → retrieve_advice(search_advice_ok, 3) → generate_answer`

## Scénario 2 — Données région, API indisponible (dégradation propre)

**Question :** « Quelle est l'incidence de la grippe en Bretagne cette
semaine ? »

- Intention classifiée : `donnees`, région extraite du texte libre : `53`
  (Bretagne) — sans que l'utilisateur ne donne le code INSEE
- `fetch_data` : l'appel à `get_incidence` échoue (API `/data` non démarrée,
  `ConnectionError`), journalisé (`get_incidence_echec`)
- Réponse : **« Je ne peux pas inventer ou estimer ces chiffres »** — le
  garde-fou anti-hallucination fonctionne même quand l'outil échoue

Routage : `classify_intent(donnees, région=53) → fetch_data(get_incidence_echec) → retrieve_advice(non_necessaire) → generate_answer`

## Scénario 3 — Question hors périmètre

**Question :** « Quelle est la capitale de l'Australie ? »

- Intention classifiée : `hors_perimetre`
- Aucun outil appelé, réponse de refus renvoyée directement (pas d'appel
  LLM pour `generate_answer` — court-circuité par construction)

Routage : `classify_intent(hors_perimetre) → generate_answer(reponse_hors_perimetre)`

## Scénario 4 — Prévision sans région : boucle de clarification

**Question :** « Quelle sera la prévision la semaine prochaine ? »

- Intention classifiée : `prevision`, mais aucune région identifiable dans
  la question
- `clarification_necessaire = true` → le graphe s'arrête au nœud `clarify`
  et retourne une question à l'utilisateur plutôt que de deviner une région

Routage : `classify_intent(prevision, clarification_necessaire=true) → clarify`

## Reproduire

```bash
python -m backend.agent.agent "Comment se faire vacciner contre la grippe ?"
```

Nécessite `LLM_API_KEY` dans `.env` (voir `.env.example`) et, pour les
scénarios impliquant `/data`/`/predict`, ces API démarrées.
