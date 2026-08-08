"""Point d'entrée réel de l'agent ÉpiScope (C8).

Construit le LLM réellement configuré (voir backend/agent/config.py et
docs/choix-llm.md, C7) et l'utilise pour compiler/exécuter le graphe
(backend/agent/graph.py). Nécessite LLM_API_KEY dans .env.
"""
from __future__ import annotations

from backend.agent import config
from backend.agent.graph import construire_graphe
from backend.agent.state import AgentState


def construire_llm():
    if config.LLM_PROVIDER != "anthropic":
        raise NotImplementedError(f"Fournisseur LLM non supporté : {config.LLM_PROVIDER!r} (voir docs/choix-llm.md)")
    if not config.LLM_API_KEY:
        raise RuntimeError(
            "LLM_API_KEY manquant. Renseigner .env (voir .env.example) avec une clé API Anthropic "
            "pour activer l'agent conversationnel (C8)."
        )
    from langchain_anthropic import ChatAnthropic

    return ChatAnthropic(model=config.LLM_MODEL, temperature=config.LLM_TEMPERATURE, api_key=config.LLM_API_KEY)


def repondre(question: str) -> AgentState:
    llm = construire_llm()
    graphe = construire_graphe(llm)
    return graphe.invoke({"question": question, "routage_log": []})


if __name__ == "__main__":
    import json
    import sys

    # La console Windows par défaut (cp1252) ne sait pas afficher tous les
    # caractères Unicode qu'un LLM peut renvoyer (emoji, etc.) — bug réel
    # rencontré lors du premier appel réel (cf. INCIDENTS.md).
    sys.stdout.reconfigure(encoding="utf-8")

    q = " ".join(sys.argv[1:]) or "Quelle est l'incidence de la grippe en Bretagne ?"
    resultat = repondre(q)
    print(json.dumps(resultat, ensure_ascii=False, indent=2, default=str))
