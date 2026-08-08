"""Authentification par clé API statique — même mécanisme que backend/api_data
(voir docs/architecture.md §4). Dupliqué plutôt que partagé : les deux API
sont volontairement des services indépendants (cf. C9 vs C5)."""
from __future__ import annotations

from fastapi import Header, HTTPException, status

from data_pipeline import config


def verifier_cle_api(x_api_key: str = Header(...)) -> None:
    if x_api_key != config.API_SECRET_KEY:
        raise HTTPException(status_code=status.HTTP_401_UNAUTHORIZED, detail="Clé API invalide ou manquante")
