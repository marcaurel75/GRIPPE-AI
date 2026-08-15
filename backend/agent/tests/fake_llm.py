"""LLM factice pour tester l'agent (C8) sans clé API réelle.

Retourne des réponses préconfigurées, dans l'ordre des appels — permet de
tester la MÉCANIQUE de la boucle agent/outils (LangGraph), indépendamment de
la qualité de compréhension d'un vrai LLM (qui ne peut être vérifiée
qu'avec une clé API réelle, cf. backend/agent/agent.py). Chaque réponse
préconfigurée est :
  - une chaîne : réponse finale en texte, aucun outil demandé
  - une liste de `{"name": ..., "args": {...}}` : le LLM décide d'appeler
    ces outils (éventuellement plusieurs en un seul tour)

Renvoie de vrais `AIMessage` (pas une classe maison) : le graphe s'appuie
sur `langgraph.prebuilt.ToolNode`/`tools_condition`, qui attendent des
messages LangChain réels, pas un duck-type approximatif.
"""
from __future__ import annotations

from dataclasses import dataclass, field
from typing import Any

from langchain_core.messages import AIMessage


@dataclass
class FakeLLM:
    # File des réponses à renvoyer, dans l'ordre, une par appel à invoke().
    reponses: list[Any] = field(default_factory=list)
    # Historique de tous les appels reçus (les listes de messages envoyées),
    # utile pour vérifier ce que le "LLM" a effectivement vu.
    appels: list = field(default_factory=list)

    def bind_tools(self, outils):
        # Interface attendue par agent.py (llm.bind_tools(OUTILS)) : ne fait
        # rien de spécial ici, le FakeLLM connaît déjà ses réponses à l'avance.
        return self

    def invoke(self, messages) -> AIMessage:
        self.appels.append(messages)
        if not self.reponses:
            raise AssertionError("FakeLLM : plus de réponse préconfigurée pour cet appel")
        brut = self.reponses.pop(0)
        if isinstance(brut, str):
            # Réponse texte simple : pas d'appel d'outil.
            return AIMessage(content=brut)
        # Sinon, `brut` est une liste de demandes d'appels d'outils : on
        # construit le format attendu par LangGraph (id, name, args).
        appels_outils = [{"id": f"appel-{i}", "name": a["name"], "args": a["args"]} for i, a in enumerate(brut)]
        return AIMessage(content="", tool_calls=appels_outils)
