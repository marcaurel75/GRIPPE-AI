"""API de l'agent conversationnel (C10 — point d'intégration entre le
frontend et la Brique 2). Expose POST /agent/chat, qui exécute le graphe
LangGraph (backend/agent/graph.py) avec le LLM réellement configuré."""
from __future__ import annotations

import logging

from fastapi import Depends, FastAPI, HTTPException, status
from fastapi.middleware.cors import CORSMiddleware
from prometheus_fastapi_instrumentator import Instrumentator

from backend.agent.agent import construire_llm
from backend.agent.graph import construire_graphe
from backend.agent.schemas import ChatRequest, ChatResponse
from backend.api_data.auth import verifier_cle_api

logger = logging.getLogger(__name__)

app = FastAPI(
    title="ÉpiScope — API de l'agent",
    description="Explique en langage naturel l'incidence/la prévision de la grippe et oriente vers des conseils de prévention (Brique 2).",
    version="0.1.0",
)
# Cf. backend/api_data/main.py pour la justification (bug réel, INCIDENTS.md).
app.add_middleware(
    CORSMiddleware,
    allow_origins=["http://localhost:3000", "http://127.0.0.1:3000", "http://localhost:5173", "http://127.0.0.1:5173"],
    allow_methods=["POST"],
    allow_headers=["X-API-Key", "Content-Type"],
)
Instrumentator().instrument(app).expose(app)  # GET /metrics (C20)

_llm = None


def _obtenir_llm():
    global _llm
    if _llm is None:
        _llm = construire_llm()
    return _llm


@app.get("/health")
def health() -> dict:
    try:
        _obtenir_llm()
        return {"statut": "ok", "llm_configure": True}
    except Exception:
        return {"statut": "degrade", "llm_configure": False}


@app.post("/agent/chat", response_model=ChatResponse, dependencies=[Depends(verifier_cle_api)])
def chat(requete: ChatRequest) -> ChatResponse:
    try:
        llm = _obtenir_llm()
    except (RuntimeError, NotImplementedError) as exc:
        raise HTTPException(status.HTTP_503_SERVICE_UNAVAILABLE, str(exc)) from exc

    graphe = construire_graphe(llm)
    etat_final = graphe.invoke({"question": requete.question, "routage_log": []})

    return ChatResponse(
        question=requete.question,
        intention=etat_final.get("intention", "hors_perimetre"),
        region_code_insee=etat_final.get("region_code_insee"),
        reponse=etat_final.get("reponse") or "",
        routage_log=etat_final.get("routage_log", []),
    )
