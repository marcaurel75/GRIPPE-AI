"""État partagé du graphe LangGraph (C8)."""
from __future__ import annotations

from typing import Literal, TypedDict

Intention = Literal["donnees", "prevision", "conseil", "donnees_et_conseil", "prevision_et_conseil", "hors_perimetre"]


class EtapeRoutage(TypedDict):
    """Une entrée du journal de routage (C8 — logs de routage)."""

    noeud: str
    decision: str
    details: dict


class AgentState(TypedDict, total=False):
    question: str
    region_code_insee: str | None

    intention: Intention
    clarification_necessaire: bool
    message_clarification: str | None

    donnees_incidence: dict | None
    donnees_prevision: dict | None
    sections_conseil: list[dict]

    reponse: str | None
    routage_log: list[EtapeRoutage]
