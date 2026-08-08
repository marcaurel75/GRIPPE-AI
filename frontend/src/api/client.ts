// Client HTTP vers les 3 API backend réelles. Appelées directement depuis
// le navigateur avec la clé API en en-tête (déploiement local uniquement,
// cf. docker-compose.yml) — une mise en production réelle exposerait ces
// API derrière une passerelle qui masquerait la clé au client, hors
// périmètre de ce projet à déploiement local.
import type { ChatResponse, PageIndicateurHebdo, PredictionResponse } from "./types";
import { ApiError } from "./types";

const API_DATA_URL = import.meta.env.VITE_API_DATA_URL || "http://localhost:8000";
const API_PREDICT_URL = import.meta.env.VITE_API_PREDICT_URL || "http://localhost:8001";
const API_AGENT_URL = import.meta.env.VITE_API_AGENT_URL || "http://localhost:8002";
const API_KEY = import.meta.env.VITE_API_KEY || "changeme";

async function appelerApi<T>(url: string, options: RequestInit = {}): Promise<T> {
  const reponse = await fetch(url, {
    ...options,
    headers: {
      "Content-Type": "application/json",
      "X-API-Key": API_KEY,
      ...options.headers,
    },
  });
  if (!reponse.ok) {
    const corps = await reponse.text();
    throw new ApiError(`Erreur API (${reponse.status}) : ${corps}`, reponse.status);
  }
  return reponse.json() as Promise<T>;
}

export function recupererIndicateurs(regionCodeInsee: string, pageSize = 8): Promise<PageIndicateurHebdo> {
  const params = new URLSearchParams({ region: regionCodeInsee, page: "1", page_size: String(pageSize) });
  return appelerApi<PageIndicateurHebdo>(`${API_DATA_URL}/data/indicateurs?${params}`);
}

export function recupererPrevision(regionCodeInsee: string): Promise<PredictionResponse> {
  return appelerApi<PredictionResponse>(`${API_PREDICT_URL}/predict`, {
    method: "POST",
    body: JSON.stringify({ region_code_insee: regionCodeInsee }),
  });
}

export function envoyerMessageAgent(question: string): Promise<ChatResponse> {
  return appelerApi<ChatResponse>(`${API_AGENT_URL}/agent/chat`, {
    method: "POST",
    body: JSON.stringify({ question }),
  });
}
