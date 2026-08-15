"""Outils de l'agent (C8), exposés au LLM via tool-calling natif (LangChain
`@tool`) plutôt que sélectionnés par une classification Python — c'est le
LLM qui décide lui-même, à chaque tour, quel outil appeler et avec quels
arguments (voir backend/agent/agent.py). Ils appellent NOS API internes
(jamais de calcul ou de chiffre inventé par le LLM — garde-fou
anti-hallucination, cf. docs/architecture.md §2) :

  - get_incidence  -> API /data    (C5, Brique "données")
  - get_forecast   -> API /predict (C9, Brique 1 "modèle")
  - search_advice  -> RAG local sur les fiches SPF/Ameli (backend/agent/rag/)

La validation du code région est structurelle (dans l'outil, qui lève une
erreur explicite renvoyée au LLM) plutôt que pré-filtrée par du routage
Python en amont — le LLM reste libre de réessayer ou de demander une
clarification à l'utilisateur en fonction de l'erreur reçue.
"""
from __future__ import annotations

import logging

import requests
# @tool : décorateur LangChain qui transforme une fonction Python (avec sa
# docstring) en outil utilisable par un LLM — la docstring EST la
# description que le LLM lit pour savoir quand/comment appeler l'outil.
from langchain_core.tools import tool

from backend.agent import config
from backend.agent.rag.retriever import retrieve_advice
from data_pipeline import config as data_config

logger = logging.getLogger(__name__)

# Les 13 codes INSEE région métropolitains valides, avec leur nom — sert à la
# fois de validation et de message d'erreur explicite pour le LLM.
REGIONS_VALIDES = {
    "11": "Île-de-France",
    "24": "Centre-Val de Loire",
    "27": "Bourgogne-Franche-Comté",
    "28": "Normandie",
    "32": "Hauts-de-France",
    "44": "Grand Est",
    "52": "Pays de la Loire",
    "53": "Bretagne",
    "75": "Nouvelle-Aquitaine",
    "76": "Occitanie",
    "84": "Auvergne-Rhône-Alpes",
    "93": "Provence-Alpes-Côte d'Azur",
    "94": "Corse",
}


def _headers() -> dict:
    # En-tête d'authentification commun à tous les appels vers api_data/api_predict.
    return {"X-API-Key": data_config.API_SECRET_KEY}


def _valider_region(region_code_insee: str) -> str:
    if region_code_insee not in REGIONS_VALIDES:
        # Erreur volontairement détaillée (liste tous les codes valides) :
        # capturée par ToolNode(handle_tool_errors=True) et renvoyée au LLM,
        # qui peut alors se corriger ou demander une clarification.
        raise ValueError(
            f"Code région INSEE inconnu : {region_code_insee!r}. Codes valides : "
            + ", ".join(f"{code} ({nom})" for code, nom in REGIONS_VALIDES.items())
        )
    return region_code_insee


@tool
def get_incidence(region_code_insee: str, page_size: int = 4) -> dict:
    """Renvoie les dernières valeurs d'incidence OBSERVÉES (grippe, IRA, gastro,
    urgences/SOS Médecins, météo, calendrier scolaire) pour une région
    française, les plus récentes en premier. À utiliser pour toute question
    portant sur des chiffres passés ou actuels (jamais pour une prévision).
    region_code_insee doit être un des 13 codes INSEE région métropolitains
    (ex: '75' pour Nouvelle-Aquitaine, '11' pour Île-de-France, '53' pour
    Bretagne)."""
    region = _valider_region(region_code_insee)
    # Appelle l'API /data (C5) — page 1 pour obtenir les données les plus récentes.
    reponse = requests.get(
        f"{config.API_DATA_URL}/data/indicateurs",
        params={"region": region, "page": 1, "page_size": page_size},
        headers=_headers(),
        timeout=10,
    )
    reponse.raise_for_status()
    return reponse.json()


@tool
def get_forecast(region_code_insee: str) -> dict:
    """Renvoie la PRÉVISION du modèle ÉpiScope pour l'incidence de la grippe à
    S+1 (la semaine prochaine) dans une région française — un chiffre
    incertain (modèle statistique), à toujours présenter explicitement comme
    une prévision et jamais comme une observation. region_code_insee doit
    être un des 13 codes INSEE région métropolitains."""
    region = _valider_region(region_code_insee)
    # Appelle l'API /predict (C9) — POST car cela déclenche potentiellement
    # un calcul (et un enregistrement en base) côté service.
    reponse = requests.post(
        f"{config.API_PREDICT_URL}/predict",
        json={"region_code_insee": region},
        headers=_headers(),
        timeout=10,
    )
    reponse.raise_for_status()
    return reponse.json()


@tool
def search_advice(requete: str, k: int = 3) -> str:
    """Recherche dans les fiches officielles de prévention de la grippe
    saisonnière (Santé publique France, Ameli) : vaccination, gestes
    barrières, publics à risque, symptômes. À utiliser pour toute question de
    conseil ou de prévention — jamais pour des chiffres d'incidence."""
    # Délègue directement au RAG local (pas d'appel HTTP, tout se passe en process).
    return retrieve_advice(requete, k=k)


# Liste effectivement liée au LLM via llm.bind_tools(OUTILS) dans agent.py.
OUTILS = [get_incidence, get_forecast, search_advice]
