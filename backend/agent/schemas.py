from __future__ import annotations

from pydantic import BaseModel


class ChatRequest(BaseModel):
    question: str


class EtapeRoutageOut(BaseModel):
    noeud: str
    decision: str
    details: dict


class ChatResponse(BaseModel):
    question: str
    intention: str
    region_code_insee: str | None
    reponse: str
    routage_log: list[EtapeRoutageOut]
