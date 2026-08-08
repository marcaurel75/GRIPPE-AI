"""Paramétrage du service LLM (C8) — voir docs/choix-llm.md (C7) pour la
justification du choix d'Anthropic Claude."""
from __future__ import annotations

import os

from data_pipeline.config import _env

LLM_PROVIDER = _env("LLM_PROVIDER", "anthropic")
LLM_API_KEY = os.getenv("LLM_API_KEY")
LLM_MODEL = _env("LLM_MODEL", "claude-sonnet-4-5-20250929")
# Température basse : on privilégie la fidélité aux données fournies par les
# outils à la créativité, cohérent avec le garde-fou anti-hallucination.
LLM_TEMPERATURE = float(_env("LLM_TEMPERATURE", "0.1"))

API_DATA_URL = _env("API_DATA_URL", "http://localhost:8000")
API_PREDICT_URL = _env("API_PREDICT_URL", "http://localhost:8001")
