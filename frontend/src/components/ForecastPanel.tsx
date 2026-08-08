import { useState } from "react";
import { recupererPrevision } from "../api/client";
import type { PredictionResponse } from "../api/types";

interface ForecastPanelProps {
  regionCodeInsee: string;
}

export function ForecastPanel({ regionCodeInsee }: ForecastPanelProps) {
  const [prevision, setPrevision] = useState<PredictionResponse | null>(null);
  const [erreur, setErreur] = useState<string | null>(null);
  const [chargement, setChargement] = useState(false);

  async function demanderPrevision() {
    setChargement(true);
    setErreur(null);
    setPrevision(null);
    try {
      const resultat = await recupererPrevision(regionCodeInsee);
      setPrevision(resultat);
    } catch (e: unknown) {
      setErreur(e instanceof Error ? e.message : "Erreur inconnue");
    } finally {
      setChargement(false);
    }
  }

  return (
    <div>
      <button type="button" onClick={demanderPrevision} disabled={chargement}>
        {chargement ? "Calcul en cours…" : "Obtenir la prévision S+1"}
      </button>
      {erreur && (
        <p role="alert">
          Prévision indisponible : {erreur}
          {erreur.includes("503") && " (aucun modèle en production pour l'instant)"}
        </p>
      )}
      {prevision && (
        <div data-testid="forecast-result">
          <p>
            <strong>Prévision semaine {prevision.numero_semaine_iso_cible}</strong> ({prevision.annee_cible}) :{" "}
            {prevision.incidence_grippe_prevue.toFixed(1)} / 100k
          </p>
          <p>
            Intervalle indicatif : {prevision.intervalle_confiance_bas.toFixed(1)} –{" "}
            {prevision.intervalle_confiance_haut.toFixed(1)}
          </p>
          <p style={{ fontSize: "0.8rem", color: "#666" }}>Modèle : {prevision.version_modele} (prévision, pas une observation)</p>
        </div>
      )}
    </div>
  );
}
