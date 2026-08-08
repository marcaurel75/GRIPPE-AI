"""Outils de l'agent (C8) : appellent NOS API internes (jamais de calcul ou
de chiffre inventé par le LLM — garde-fou anti-hallucination, cf.
docs/architecture.md §2).

  - get_incidence  -> API /data    (C5, Brique "données")
  - get_forecast   -> API /predict (C9, Brique 1 "modèle")
  - search_advice  -> RAG local sur les fiches SPF/Ameli (backend/agent/rag/)
"""
from __future__ import annotations

import logging

import requests

from backend.agent import config
from backend.agent.rag.retriever import RetrieverRAG
from data_pipeline import config as data_config

logger = logging.getLogger(__name__)

_retriever: RetrieverRAG | None = None


def _headers() -> dict:
    return {"X-API-Key": data_config.API_SECRET_KEY}


def get_incidence(region_code_insee: str, page_size: int = 4) -> dict:
    """Dernières valeurs d'incidence connues pour une région (API /data, C5)."""
    reponse = requests.get(
        f"{config.API_DATA_URL}/data/indicateurs",
        params={"region": region_code_insee, "page": 1, "page_size": page_size},
        headers=_headers(),
        timeout=10,
    )
    reponse.raise_for_status()
    return reponse.json()


def get_forecast(region_code_insee: str) -> dict:
    """Prévision de l'incidence grippe à S+1 pour une région (API /predict, C9)."""
    reponse = requests.post(
        f"{config.API_PREDICT_URL}/predict",
        json={"region_code_insee": region_code_insee},
        headers=_headers(),
        timeout=10,
    )
    reponse.raise_for_status()
    return reponse.json()


def search_advice(requete: str, k: int = 3) -> list[dict]:
    """Recherche RAG dans les fiches de prévention SPF/Ameli."""
    global _retriever
    if _retriever is None:
        _retriever = RetrieverRAG()
    sections = _retriever.rechercher(requete, k=k)
    return [
        {"titre_document": s.titre_document, "titre_section": s.titre_section, "source": s.source, "texte": s.texte}
        for s in sections
    ]
