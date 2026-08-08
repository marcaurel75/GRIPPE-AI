"""Graphe LangGraph de l'agent ÉpiScope (C8).

Nœuds : classify_intent -> clarify (fin, boucle de clarification) |
        fetch_data -> retrieve_advice -> generate_answer

`construire_graphe(llm)` prend le LLM en paramètre plutôt que de le
construire lui-même : cela permet de tester tout le routage et la logique
des nœuds avec un LLM factice (voir backend/agent/tests/), indépendamment
de la disponibilité d'une clé API réelle (cf. backend/agent/agent.py pour
le vrai point d'entrée, qui construit le LLM Anthropic réel).
"""
from __future__ import annotations

import json
import logging

from langgraph.graph import END, StateGraph

from backend.agent.logging_routage import journaliser
from backend.agent.prompts import PROMPT_CLASSIFICATION, PROMPT_SYSTEME, construire_prompt_reponse
from backend.agent.state import AgentState
from backend.agent.tools import get_forecast, get_incidence, search_advice

logger = logging.getLogger(__name__)

REGIONS_VALIDES = {"11", "24", "27", "28", "32", "44", "52", "53", "75", "76", "84", "93", "94"}

INTENTIONS_AVEC_DONNEES = {"donnees", "donnees_et_conseil"}
INTENTIONS_AVEC_PREVISION = {"prevision", "prevision_et_conseil"}
INTENTIONS_AVEC_CONSEIL = {"conseil", "donnees_et_conseil", "prevision_et_conseil"}
INTENTIONS_NECESSITANT_REGION = INTENTIONS_AVEC_DONNEES | INTENTIONS_AVEC_PREVISION


def _extraire_contenu(reponse) -> str:
    return reponse.content if hasattr(reponse, "content") else str(reponse)


def _extraire_json(contenu: str) -> dict:
    """Certains LLM (dont Claude) entourent parfois leur réponse JSON de
    balises markdown (```json ... ```) malgré la consigne « réponds
    uniquement avec un objet JSON ». On retire ces balises avant de parser,
    plutôt que d'échouer et de replier systématiquement sur hors_perimetre —
    bug réel détecté lors du premier appel réel à l'API (cf. INCIDENTS.md)."""
    nettoye = contenu.strip()
    if nettoye.startswith("```"):
        nettoye = nettoye.strip("`")
        if nettoye.startswith("json"):
            nettoye = nettoye[4:]
        nettoye = nettoye.strip()
    return json.loads(nettoye)


def _noeud_classify_intent(llm):
    def _fn(state: AgentState) -> AgentState:
        prompt = PROMPT_CLASSIFICATION.format(question=state["question"])
        contenu = _extraire_contenu(llm.invoke(prompt))
        try:
            classification = _extraire_json(contenu)
        except (json.JSONDecodeError, TypeError):
            logger.warning("classify_intent : réponse LLM non-JSON, repli sur hors_perimetre : %r", contenu)
            classification = {}

        intention = classification.get("intention", "hors_perimetre")
        region = classification.get("region_code_insee")
        if region not in REGIONS_VALIDES:
            region = None

        clarification_necessaire = bool(classification.get("clarification_necessaire")) or (
            intention in INTENTIONS_NECESSITANT_REGION and region is None
        )
        message_clarification = classification.get("message_clarification") or (
            "Pour quelle région souhaitez-vous cette information ? (nom ou code région INSEE)"
            if clarification_necessaire
            else None
        )

        state["intention"] = intention
        state["region_code_insee"] = region
        state["clarification_necessaire"] = clarification_necessaire
        state["message_clarification"] = message_clarification
        journaliser(state, "classify_intent", intention, region=region, clarification_necessaire=clarification_necessaire)
        return state

    return _fn


def _noeud_clarify(state: AgentState) -> AgentState:
    state["reponse"] = state["message_clarification"]
    journaliser(state, "clarify", "question_de_clarification_posee", message=state["message_clarification"])
    return state


def _noeud_fetch_data(state: AgentState) -> AgentState:
    intention = state["intention"]
    region = state["region_code_insee"]

    if intention in INTENTIONS_AVEC_DONNEES and region:
        try:
            state["donnees_incidence"] = get_incidence(region)
            journaliser(state, "fetch_data", "get_incidence_ok", region=region)
        except Exception as exc:  # noqa: BLE001 - l'agent doit dégrader proprement, pas planter
            state["donnees_incidence"] = None
            journaliser(state, "fetch_data", "get_incidence_echec", region=region, erreur=str(exc))

    if intention in INTENTIONS_AVEC_PREVISION and region:
        try:
            state["donnees_prevision"] = get_forecast(region)
            journaliser(state, "fetch_data", "get_forecast_ok", region=region)
        except Exception as exc:  # noqa: BLE001
            state["donnees_prevision"] = None
            journaliser(state, "fetch_data", "get_forecast_echec", region=region, erreur=str(exc))

    if intention not in INTENTIONS_NECESSITANT_REGION:
        journaliser(state, "fetch_data", "aucun_outil_necessaire", intention=intention)

    return state


def _noeud_retrieve_advice(state: AgentState) -> AgentState:
    if state["intention"] in INTENTIONS_AVEC_CONSEIL:
        sections = search_advice(state["question"])
        state["sections_conseil"] = sections
        journaliser(state, "retrieve_advice", "search_advice_ok", n_resultats=len(sections))
    else:
        state["sections_conseil"] = []
        journaliser(state, "retrieve_advice", "search_advice_non_necessaire", intention=state["intention"])
    return state


def _noeud_generate_answer(llm):
    def _fn(state: AgentState) -> AgentState:
        if state["intention"] == "hors_perimetre":
            state["reponse"] = (
                "Je ne réponds qu'aux questions sur l'incidence de la grippe, sa prévision à "
                "S+1 par région, et les conseils de prévention associés. Cette question sort de "
                "mon périmètre."
            )
            journaliser(state, "generate_answer", "reponse_hors_perimetre")
            return state

        prompt_utilisateur = construire_prompt_reponse(state["question"], state)
        reponse = llm.invoke([("system", PROMPT_SYSTEME), ("human", prompt_utilisateur)])
        state["reponse"] = _extraire_contenu(reponse)
        journaliser(state, "generate_answer", "reponse_generee")
        return state

    return _fn


def _router_apres_classification(state: AgentState) -> str:
    if state["intention"] == "hors_perimetre":
        return "generate_answer"
    if state["clarification_necessaire"]:
        return "clarify"
    return "fetch_data"


def construire_graphe(llm):
    graphe = StateGraph(AgentState)
    graphe.add_node("classify_intent", _noeud_classify_intent(llm))
    graphe.add_node("clarify", _noeud_clarify)
    graphe.add_node("fetch_data", _noeud_fetch_data)
    graphe.add_node("retrieve_advice", _noeud_retrieve_advice)
    graphe.add_node("generate_answer", _noeud_generate_answer(llm))

    graphe.set_entry_point("classify_intent")
    graphe.add_conditional_edges(
        "classify_intent",
        _router_apres_classification,
        {"clarify": "clarify", "fetch_data": "fetch_data", "generate_answer": "generate_answer"},
    )
    graphe.add_edge("clarify", END)
    graphe.add_edge("fetch_data", "retrieve_advice")
    graphe.add_edge("retrieve_advice", "generate_answer")
    graphe.add_edge("generate_answer", END)

    return graphe.compile()
