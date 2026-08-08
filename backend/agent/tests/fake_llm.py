"""LLM factice pour tester le graphe (C8) sans clé API réelle.

Retourne des réponses préconfigurées, dans l'ordre des appels — permet de
tester le ROUTAGE et la mécanique des nœuds (LangGraph), indépendamment de
la qualité de compréhension d'un vrai LLM (qui ne peut être vérifiée
qu'avec une clé API réelle, cf. backend/agent/agent.py)."""
from __future__ import annotations

from dataclasses import dataclass, field


@dataclass
class FakeMessage:
    content: str


@dataclass
class FakeLLM:
    reponses: list[str] = field(default_factory=list)
    appels: list = field(default_factory=list)

    def invoke(self, prompt) -> FakeMessage:
        self.appels.append(prompt)
        if not self.reponses:
            raise AssertionError("FakeLLM : plus de réponse préconfigurée pour cet appel")
        return FakeMessage(self.reponses.pop(0))
