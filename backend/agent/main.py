"""API de l'agent conversationnel (C10 — point d'intégration entre le
frontend et la Brique 2). Expose POST /agent/chat, qui exécute le graphe
LangGraph (backend/agent/agent.py) avec le LLM réellement configuré."""
from __future__ import annotations

import logging
# uuid : génère un identifiant de conversation quand le frontend n'en fournit pas.
import uuid

from fastapi import Depends, FastAPI, Header, HTTPException, status
from fastapi.middleware.cors import CORSMiddleware
from langchain_core.messages import HumanMessage
from prometheus_fastapi_instrumentator import Instrumentator
from pydantic import BaseModel

from backend.agent.agent import _messages_du_tour_courant, get_agent, obtenir_llm, reponse_finale, routage_log
from data_pipeline import config

logger = logging.getLogger(__name__)

# --- Authentification par clé API statique (même mécanisme que backend/api_data,
# dupliqué plutôt que partagé : les deux API sont volontairement des services
# indépendants, cf. C10 vs C5 — voir docs/architecture.md §4) ---


def verifier_cle_api(x_api_key: str = Header(...)) -> None:
    # Comparaison simple attendu vs reçu ; l'en-tête est déclaré obligatoire
    # via Header(...) (FastAPI répond 422 automatiquement s'il est absent).
    if x_api_key != config.API_SECRET_KEY:
        raise HTTPException(status_code=status.HTTP_401_UNAUTHORIZED, detail="Clé API invalide ou manquante")


# --- Schémas Pydantic ---


class ChatRequest(BaseModel):
    question: str
    # Identifiant de conversation (mémoire multi-tours via SqliteSaver, cf.
    # backend/agent/agent.py). Omis => nouvelle conversation ; renvoyé dans
    # ChatResponse.conversation_id pour être réutilisé au tour suivant.
    conversation_id: str | None = None


class EtapeRoutageOut(BaseModel):
    # Reflète exactement la forme d'EtapeRoutage (backend/agent/logging_routage.py).
    noeud: str
    decision: str
    details: dict


class ChatResponse(BaseModel):
    question: str
    intention: str
    region_code_insee: str | None
    reponse: str
    routage_log: list[EtapeRoutageOut]
    conversation_id: str


# --- API ---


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


@app.get("/health")
def health() -> dict:
    try:
        # Tente de construire (ou récupérer) le client LLM : si la clé API
        # est absente/invalide, ceci lève une exception, sans jamais
        # appeler réellement le LLM (pas de coût, pas de latence réseau).
        obtenir_llm()
        return {"statut": "ok", "llm_configure": True}
    except Exception:
        return {"statut": "degrade", "llm_configure": False}


def _deriver_intention_et_region(messages: list) -> tuple[str, str | None]:
    """Résumé a posteriori des outils réellement appelés par le LLM pour CE
    tour, pour la traçabilité (C8) et la compatibilité du contrat d'API — ne
    PILOTE rien : l'agent a déjà agi avant que cette fonction ne soit
    appelée, elle ne fait qu'observer ce qui s'est passé (cf.
    backend/agent/agent.py, où c'est le LLM qui décide quels outils
    appeler)."""
    outils_appeles: set[str] = set()
    region: str | None = None
    # Parcourt les messages de ce tour et relève quels outils ont été
    # appelés, ainsi que la région éventuellement passée en argument.
    for message in _messages_du_tour_courant(messages):
        for appel in getattr(message, "tool_calls", None) or []:
            outils_appeles.add(appel["name"])
            if appel.get("args", {}).get("region_code_insee"):
                region = appel["args"]["region_code_insee"]

    a_donnees = "get_incidence" in outils_appeles
    a_prevision = "get_forecast" in outils_appeles
    a_conseil = "search_advice" in outils_appeles

    # Combine les 3 booléens en une étiquette d'intention lisible, utilisée
    # côté frontend/traçabilité (mais qui ne pilote aucune logique métier).
    if a_donnees and a_conseil:
        intention = "donnees_et_conseil"
    elif a_prevision and a_conseil:
        intention = "prevision_et_conseil"
    elif a_donnees:
        intention = "donnees"
    elif a_prevision:
        intention = "prevision"
    elif a_conseil:
        intention = "conseil"
    else:
        # Aucun outil appelé : soit hors périmètre (refus), soit demande de
        # clarification (voir le prompt système).
        intention = "hors_perimetre_ou_clarification"

    return intention, region


@app.post("/agent/chat", response_model=ChatResponse, dependencies=[Depends(verifier_cle_api)])
def chat(requete: ChatRequest) -> ChatResponse:
    try:
        graphe = get_agent()
    except (RuntimeError, NotImplementedError) as exc:
        # Agent non configuré (clé API manquante, fournisseur non supporté) :
        # 503 explicite plutôt qu'un crash 500 générique.
        raise HTTPException(status.HTTP_503_SERVICE_UNAVAILABLE, str(exc)) from exc

    # Réutilise l'identifiant de conversation fourni, ou en génère un nouveau.
    conversation_id = requete.conversation_id or str(uuid.uuid4())
    configuration = {"configurable": {"thread_id": conversation_id}}
    # Exécute le graphe LangGraph avec la nouvelle question de l'utilisateur.
    etat_final = graphe.invoke({"messages": [HumanMessage(requete.question)]}, config=configuration)
    messages = etat_final.get("messages", [])

    intention, region = _deriver_intention_et_region(messages)

    return ChatResponse(
        question=requete.question,
        intention=intention,
        region_code_insee=region,
        reponse=reponse_finale(messages),
        routage_log=routage_log(messages),
        conversation_id=conversation_id,
    )
