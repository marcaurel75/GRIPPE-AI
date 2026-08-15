"""Utilitaires communs aux scripts d'ingestion (C1).

Principe de tolérance aux pannes : une source qui échoue (timeout,
changement de format amont, indisponibilité) ne doit jamais interrompre
l'ingestion des autres sources. Chaque script `ingest()` capture ses propres
exceptions et retourne un `IngestionResult` ; l'orchestrateur (`run_all.py`)
ne fait par ailleurs aucune hypothèse de succès avant d'enchaîner sur la
source suivante.
"""
from __future__ import annotations

import logging
# dataclass : génère automatiquement __init__/__repr__/__eq__ pour une
# classe qui ne fait que porter des données (pas de logique métier).
from dataclasses import dataclass

# requests : client HTTP utilisé pour appeler les 4 API sources.
import requests

logger = logging.getLogger(__name__)

# Délai maximum (secondes) avant d'abandonner un appel HTTP.
DEFAULT_TIMEOUT = 30
# Identifiant envoyé dans l'en-tête User-Agent de chaque requête — bonne
# pratique vis-à-vis des API publiques (traçabilité, contact en cas de souci).
USER_AGENT = "EpiScope/0.1 (projet de certification RNCP37827 - usage non commercial)"


@dataclass
class IngestionResult:
    """Résultat structuré renvoyé par chaque `ingest()` (voir tolérance aux
    pannes ci-dessus) : nom de la source, succès ou non, nombre de lignes
    effectivement ingérées, et message d'erreur le cas échéant."""

    source: str
    succes: bool
    lignes_ingerees: int = 0
    erreur: str | None = None


def http_get(url: str, params: dict | None = None, timeout: int = DEFAULT_TIMEOUT, accept: str = "application/json") -> requests.Response:
    # En-têtes communs à tous les appels : identification + format attendu.
    headers = {"User-Agent": USER_AGENT, "Accept": accept}
    response = requests.get(url, params=params, headers=headers, timeout=timeout)
    # Lève une exception si le code HTTP indique une erreur (4xx/5xx) —
    # laissée volontairement remonter : c'est aux scripts appelants de
    # décider comment la tolérer (cf. docstring du module).
    response.raise_for_status()
    return response


def fetch_all_opendatasoft_records(
    base_records_url: str,
    where: str | None = None,
    order_by: str | None = None,
    page_size: int = 100,
    max_records: int = 50_000,
) -> list[dict]:
    """Pagine sur l'API Explore v2.1 (Opendatasoft) jusqu'à épuisement des résultats.

    Utilisée pour SPF ODISSÉ (ex-Géodes) et le calendrier scolaire
    (data.education.gouv.fr), qui exposent toutes deux cette même API.
    """
    records: list[dict] = []
    offset = 0
    # Boucle de pagination : demande des pages de `page_size` enregistrements
    # tant qu'il en reste, jusqu'à `max_records` au maximum (garde-fou).
    while offset < max_records:
        params = {"limit": page_size, "offset": offset}
        if where:
            # Filtre optionnel au format de requête Opendatasoft (ex: `population="-"`).
            params["where"] = where
        if order_by:
            params["order_by"] = order_by
        response = http_get(base_records_url, params=params)
        payload = response.json()
        batch = payload.get("results", [])
        records.extend(batch)
        # Une page plus petite que `page_size` signale la dernière page :
        # on arrête la pagination immédiatement.
        if len(batch) < page_size:
            break
        offset += page_size
    return records
