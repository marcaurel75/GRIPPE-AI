# Veille technologique (C6)

Cette veille porte sur les quatre domaines directement mobilisés par
ÉpiScope : architecture d'agents LLM, prévision de séries temporelles
appliquée à l'épidémiologie, monitoring de modèles ML, et cadre
réglementaire de l'IA en santé. Chaque entrée cite des sources réelles
consultées via recherche web, datées, avec une note explicite sur ce
qu'elle change (ou ne change pas) pour le projet.

**Méthode** : recherche ciblée par sujet plutôt que flux passif large,
recherches menées le 2026-08-09. Une veille en continu suivrait les mêmes
sujets via les canaux indiqués en fin de document (§6).

## 1. Architecture d'agents LLM (LangGraph)

- LangGraph a dépassé 30 000 étoiles GitHub et reste l'un des frameworks
  d'agents les plus actifs en 2026, avec des templates "deep agent" et un
  support d'exécution distribuée ajoutés en v1.1.3.
- Le rapport *State of Agent Engineering 2026* de LangChain relie plus de
  60% des incidents en production à une mauvaise gestion de l'état
  (*state*) de l'agent, et recommande des nœuds petits et centrés sur une
  seule responsabilité, plus faciles à tester isolément.
- Bonnes pratiques d'observabilité recommandées : tracer chaque étape de
  l'agent, mesurer la latence des appels LLM et la durée d'exécution des
  outils, alerter sur une latence p95 > 5s ou un taux d'erreur > 1% —
  Prometheus + Grafana étant cité comme standard 2026.

**Pertinence pour ÉpiScope** : notre graphe (`backend/agent/agent.py`) suit
déjà le principe "un nœud = une responsabilité" (`classify_intent`,
`clarify`, `fetch_data`, `retrieve_advice`, `generate_answer`), et
`docs/demo-agent-c8.md` documente le comportement de chaque nœud
individuellement — cohérent avec la pratique recommandée. Le conseil
d'observabilité (latence des appels LLM/outils via Prometheus/Grafana) est
une piste concrète pour renforcer C20 : actuellement `/agent/chat` est
instrumenté au niveau HTTP (`prometheus-fastapi-instrumentator`), mais la
latence *par nœud du graphe* n'est pas encore décomposée — amélioration
identifiée, non implémentée (hors scope de cette veille).

Sources :
[LangGraph 2026 guide](https://ai.gopubby.com/building-ai-agents-with-langgraph-2026-edition-a-step-by-step-guide-494d36e801f9),
[Agent architecture best practices 2026](https://markaicode.com/architecture/agent-architecture-best-practices-2026/),
[LangGraph state/checkpoints](https://eastondev.com/blog/en/posts/ai/20260424-langgraph-agent-architecture/)

## 2. Prévision de séries temporelles en épidémiologie (XGBoost vs deep learning)

- Les comparatifs récents sont partagés : un modèle LSTM a surpassé les
  modèles d'ensemble du CDC sur les prévisions à plus long terme, tandis
  qu'une étude 2025 sur la dengue au Bangladesh trouve XGBoost plus précis
  (erreurs les plus faibles) que les alternatives testées.
- Point de vigilance directement pertinent : la plupart des modèles
  traitent une maladie infectieuse comme une série temporelle générique
  sans encoder le contexte épidémiologique (saisonnalité, régime), ce qui
  dégrade leurs performances quand les conditions s'écartent de la
  distribution d'entraînement.
- Une revue 2026 (arXiv) souligne que le choix entre approches dépend
  surtout des caractéristiques des données, de l'horizon de prévision, et
  de l'intégration ou non du contexte épidémiologique — pas d'un gagnant
  universel.

**Pertinence pour ÉpiScope** : confirme a posteriori deux choix déjà faits
en Phase 2 — (1) XGBoost est une option défendable pour ce cas d'usage
(pas un choix par défaut arbitraire) : c'est explicitement documenté comme
compétitif voire supérieur selon les études, sans nécessiter la complexité
d'un modèle séquentiel ; (2) le point de vigilance sur le "contexte
épidémiologique" recoupe directement notre limite déjà documentée
(`model/model.py`, `INCIDENTS.md`) : notre modèle, entraîné sur ~1,5 an de
données, généralise mal d'une saison à l'autre faute d'historique
météo/incidence suffisant pour apprendre la saisonnalité — cette veille
confirme que c'est un axe d'amélioration reconnu dans la littérature, pas
une anomalie propre à notre pipeline.

Sources :
[Disease Outbreak Detection and Forecasting review (arXiv)](https://arxiv.org/html/2410.17290v1),
[Comparative ML evaluation for dengue forecasting (Scientific Reports)](https://www.nature.com/articles/s41598-025-19752-7),
[Cross-Country Learning for Infectious Disease Forecasting (arXiv)](https://arxiv.org/html/2601.20771)

## 3. Monitoring de modèles ML (Evidently et écosystème)

- Evidently propose désormais un large choix de méthodes de détection de
  dérive (PSI, divergence K-L, distance de Jensen-Shannon, distance de
  Wasserstein), avec des presets dédiés aux données numériques,
  catégorielles ou textuelles.
- Pratique 2026 observée chez les équipes matures : Evidently pour le
  reporting visuel, complété par une seconde librairie (souvent NannyML)
  pour le signal d'alerte qui déclenche réellement un ré-entraînement.
- Sans labels de vérité terrain disponibles immédiatement, la dérive de
  features et la dérive des prédictions restent surveillables — pertinent
  pour un contexte où l'incidence réelle de S+1 n'est connue qu'a
  posteriori (delai de publication Sentinelles).

**Pertinence pour ÉpiScope** : notre usage d'Evidently
(`monitoring/drift_report.py`, `monitoring/scenario_derive_episode_atypique.py`)
correspond à l'usage "reporting visuel" décrit. Le complément NannyML pour
un déclenchement automatique de ré-entraînement est une piste identifiée
pour une évolution de C11/C13 (actuellement, le déclenchement du
ré-entraînement est manuel/planifié via `model-ci.yml`, pas asservi à un
seuil de dérive détecté) — non implémenté, à considérer si le projet
évoluait vers une vraie mise en production.

Sources :
[Evidently AI — Data Drift docs](https://docs.evidentlyai.com/metrics/preset_data_drift),
[Data drift detection guide 2026](https://pythondatabench.com/article/data-drift-detection-python-evidently-nannyml-alibi-detect-2026)

## 4. Cadre réglementaire : AI Act et guide HAS/CNIL "IA en contexte de soins"

- L'AI Act européen classe les systèmes d'IA utilisés pour le diagnostic,
  l'aide à la décision clinique, la recommandation de traitement ou le
  triage patient comme **à haut risque** ; les obligations correspondantes
  (gestion des risques, gouvernance des données, documentation technique,
  supervision humaine, transparence) s'appliquent pleinement à partir
  d'août 2026.
- La Haute Autorité de Santé et la CNIL ont publié en février/mars 2026 un
  guide conjoint *"Accompagner le bon usage des systèmes d'intelligence
  artificielle en contexte de soins"*, structuré en quatre niveaux
  (obligations légales, recommandations standards, recommandations
  avancées, réflexes systématiques).

**Pertinence pour ÉpiScope, et limite assumée** : ÉpiScope est un projet de
certification à commanditaire fictif, non déployé en production, donc
**hors du champ d'application réel de l'AI Act et du guide HAS/CNIL** — pas
d'obligation légale actuelle. Cela dit, deux points de vigilance identifiés
par cette veille sont déjà, par construction, respectés par le projet : (1)
`docs/rgpd.md` documente déjà minimisation, non-réidentification et absence
de donnée personnelle — un principe central du guide HAS/CNIL ; (2) le
projet ne fait *aucune* recommandation ou décision clinique automatisée
(l'agent explique et oriente vers des fiches officielles, il ne prescrit
rien) — ce qui l'écarterait probablement de la classification "haut risque"
si le projet devait un jour être réellement déployé. Si ÉpiScope devenait
un vrai produit, une revue de conformité AI Act complète serait un
prérequis avant toute mise en production, non couverte par ce projet.

Sources :
[EU AI Act — implications for healthcare (Frontiers, 2026)](https://www.frontiersin.org/journals/digital-health/articles/10.3389/fdgth.2026.1808373/full),
[Guide HAS/CNIL, février 2026 (APHP)](https://affairesjuridiques.aphp.fr/textes/guide-has-cnil-accompagner-le-bon-usage-des-systemes-dintelligence-artificielle-en-contexte-de-soins-fevrier-2026/),
[CNIL — finalisation des recommandations IA](https://www.cnil.fr/fr/ia-finalisation-recommandations-developpement-des-systemes-ia)

## 5. Choix du LLM : Claude reste-t-il justifié ? (suivi de C7)

- Sur SWE-bench Pro, Claude Sonnet 5 (63,2%) et GPT-5.6 Sol (64,6%) sont
  quasiment à égalité ; sur l'appel d'outils (BFCL v4), les deux familles
  restent compétitives sans écart déterminant documenté.
- Point de prudence méthodologique : un audit publié le 8 juillet 2026 par
  OpenAI a révélé qu'environ 30% des tâches de SWE-bench Pro sont
  mal spécifiées (tests trop stricts, énoncés incomplets) — les scores de
  benchmark doivent être lus avec prudence, pas comme un classement absolu.

**Pertinence pour ÉpiScope** : le choix de Claude documenté dans
`docs/choix-llm.md` (C7) reste raisonnable — les benchmarks 2026 ne
montrent pas d'écart déterminant qui justifierait de reconsidérer ce choix
à ce stade, et l'exécution réelle documentée dans `docs/demo-agent-c8.md`
(4 scénarios réussis) constitue une preuve plus directement pertinente
pour ce projet qu'un benchmark générique.

Sources :
[Claude Sonnet 5 vs GPT-5.6 — benchmarks (EdenAI)](https://www.edenai.co/post/claude-sonnet-5-vs-gpt-5-6-sol-vs-gemini-3-1-benchmarks-pricing-which-to-use),
[LLM Comparison 2026 — 30+ modèles](https://iternal.ai/llm-selection-guide)

## 6. Pour poursuivre cette veille (méthode, hors périmètre de cet agent)

Cette entrée ponctuelle n'est pas un dispositif de veille continue. Pour un
suivi dans la durée, canaux identifiés comme pertinents pour les 4 sujets
ci-dessus : blog LangChain/LangGraph, arXiv (catégories cs.LG, q-bio.PE
pour l'épidémiologie computationnelle), blog Evidently AI, et le site
cnil.fr (rubrique IA) pour le volet réglementaire français.
