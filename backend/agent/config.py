"""Paramétrage du service LLM (C8) — voir docs/choix-llm.md (C7) pour la
justification du choix d'Anthropic Claude."""
from __future__ import annotations

import os

# Réutilise le même helper de lecture de variable d'environnement que
# data_pipeline/config.py, plutôt que de le dupliquer.
from data_pipeline.config import _env

# Fournisseur LLM (seul "anthropic" est actuellement implémenté, cf. agent.py::construire_llm).
LLM_PROVIDER = _env("LLM_PROVIDER", "anthropic")
# Pas de valeur par défaut ici (contrairement aux autres réglages) : une clé
# API ne doit jamais avoir de valeur "changeme" en dur.
LLM_API_KEY = os.getenv("LLM_API_KEY")
LLM_MODEL = _env("LLM_MODEL", "claude-sonnet-4-5-20250929")
# Température basse : on privilégie la fidélité aux données fournies par les
# outils à la créativité, cohérent avec le garde-fou anti-hallucination.
LLM_TEMPERATURE = float(_env("LLM_TEMPERATURE", "0.1"))

# URLs des deux autres API internes, appelées par les outils de l'agent
# (backend/agent/tools.py) — localhost par défaut (dev), surchargées par
# Docker Compose vers les noms de service (api_data, api_predict) en conteneur.
API_DATA_URL = _env("API_DATA_URL", "http://localhost:8000")
API_PREDICT_URL = _env("API_PREDICT_URL", "http://localhost:8001")
