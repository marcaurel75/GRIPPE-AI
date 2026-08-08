"""Journalisation des décisions de routage de l'agent (C8).

Chaque nœud du graphe (backend/agent/graph.py) enregistre sa décision dans
`AgentState["routage_log"]`. Ce journal est à la fois retourné à l'appelant
(traçabilité pour le frontend/l'audit) et écrit en log structuré — important
dans un contexte de santé publique où une réponse doit pouvoir être expliquée
a posteriori (pourquoi l'agent a demandé une clarification, quels outils il
a appelés, etc.).
"""
from __future__ import annotations

import logging

logger = logging.getLogger("episcope.agent.routage")


def journaliser(state: dict, noeud: str, decision: str, **details) -> None:
    entree = {"noeud": noeud, "decision": decision, "details": details}
    state.setdefault("routage_log", []).append(entree)
    logger.info("[%s] %s %s", noeud, decision, details)
