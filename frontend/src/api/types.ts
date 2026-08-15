// Types alignés sur les schémas Pydantic réels des 3 API backend :
// backend/api_data/main.py, backend/api_predict/main.py, backend/agent/main.py

// Reflète IndicateurHebdoOut (backend/api_data/main.py) : une ligne
// d'indicateurs observés pour une région x semaine donnée.
export interface IndicateurHebdo {
  region_code_insee: string;
  region_nom: string;
  annee: number;
  numero_semaine_iso: number;
  date_debut_semaine: string;
  date_fin_semaine: string;
  incidence_grippe_sentinelles: number | null;
  incidence_ira_sentinelles: number | null;
  incidence_gastro_sentinelles: number | null;
  taux_passages_urgences_grippe: number | null;
  taux_actes_sos_medecins_grippe: number | null;
  taux_passages_urgences_ira: number | null;
  taux_actes_sos_medecins_ira: number | null;
  taux_passages_urgences_gastro: number | null;
  taux_actes_sos_medecins_gastro: number | null;
  temperature_moyenne: number | null;
  humidite_moyenne: number | null;
  part_academies_en_vacances: number | null;
}

// Reflète PageIndicateurHebdo : enveloppe de pagination pour GET /data/indicateurs.
export interface PageIndicateurHebdo {
  page: number;
  page_size: number;
  total: number;
  resultats: IndicateurHebdo[];
}

// Reflète PredictionResponse (backend/api_predict/main.py) : résultat de POST /predict.
export interface PredictionResponse {
  region_code_insee: string;
  annee_cible: number;
  numero_semaine_iso_cible: number;
  incidence_grippe_prevue: number;
  intervalle_confiance_bas: number;
  intervalle_confiance_haut: number;
  version_modele: string;
}

// Reflète EtapeRoutageOut (backend/agent/main.py) : une entrée du journal de
// traçabilité de l'agent.
export interface EtapeRoutage {
  noeud: string;
  decision: string;
  details: Record<string, unknown>;
}

// Reflète ChatResponse (backend/agent/main.py) : résultat de POST /agent/chat.
export interface ChatResponse {
  question: string;
  intention: string;
  region_code_insee: string | null;
  reponse: string;
  routage_log: EtapeRoutage[];
  conversation_id: string;
}

// Erreur typée levée par le client API (frontend/src/api/client.ts) quand
// une réponse HTTP n'est pas 2xx — porte le code de statut pour permettre
// un traitement différencié côté composants (401 vs 503, etc.).
export class ApiError extends Error {
  statusCode: number;

  constructor(message: string, statusCode: number) {
    super(message);
    this.name = "ApiError";
    this.statusCode = statusCode;
  }
}
