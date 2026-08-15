"""Journalisation des décisions de routage de l'agent (C8).

`construire_etape` construit une entrée ; `routage_log()` (backend/agent/agent.py)
reconstruit tout le journal a posteriori en relisant l'historique de messages
renvoyé par le graphe — le graphe lui-même (`chatbot`/`tools`) ne porte plus
cet état, il ne fait que `MessagesState` standard. Ce journal est à la fois
retourné à l'appelant (traçabilité pour le frontend/l'audit) et écrit en log
structuré — important dans un contexte de santé publique où une réponse doit
pouvoir être expliquée a posteriori (quels outils l'agent a appelés, avec
quel résultat)."""
from __future__ import annotations

import logging
# TypedDict : structure un dict avec des clés/types fixes, sans le coût
# d'une vraie classe — sert de contrat de forme pour EtapeRoutage.
from typing import TypedDict

# Logger dédié (nom explicite plutôt que __name__) pour isoler facilement les
# logs de routage dans la supervision (Grafana/Prometheus, C20).
logger = logging.getLogger("episcope.agent.routage")


class EtapeRoutage(TypedDict):
    # Nœud du graphe qui a produit cette étape ("chatbot" ou "tools").
    noeud: str
    # Décision prise à ce nœud (ex: "appel_outils", "reponse_finale", "get_incidence_ok").
    decision: str
    # Détails libres associés (ex: liste des outils appelés).
    details: dict


def construire_etape(noeud: str, decision: str, **details) -> EtapeRoutage:
    # Construit l'entrée structurée...
    entree: EtapeRoutage = {"noeud": noeud, "decision": decision, "details": details}
    # ...et la journalise immédiatement (traçabilité même si l'appelant
    # n'utilise jamais la valeur de retour).
    logger.info("[%s] %s %s", noeud, decision, details)
    return entree
