# Image partagée pour les 3 API backend (api_data, api_predict, agent) —
# même code, mêmes dépendances ; seule la commande uvicorn diffère (voir
# docker-compose.yml). Contexte de build : racine du repo (accès à
# data_pipeline/, model/, backend/).
FROM python:3.11-slim

WORKDIR /app

COPY requirements.txt .
RUN pip install --no-cache-dir -r requirements.txt

COPY data_pipeline/ ./data_pipeline/
COPY model/ ./model/
COPY backend/ ./backend/

# Pré-télécharge le modèle d'embeddings du RAG (backend/agent/rag/retriever.py)
# dans l'image : aucun appel réseau au démarrage du conteneur `agent`.
RUN python -c "from backend.agent.rag.retriever import EmbeddingsLocales; EmbeddingsLocales()"

ENV PYTHONPATH=/app

# Commande par défaut (surchargée par docker-compose.yml pour api_predict/agent)
CMD ["uvicorn", "backend.api_data.main:app", "--host", "0.0.0.0", "--port", "8000"]
