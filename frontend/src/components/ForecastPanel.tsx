import { useState } from "react";
import { recupererPrevision } from "../api/client";
import type { PredictionResponse } from "../api/types";
import "./ForecastPanel.css";

interface ForecastPanelProps {
  regionCodeInsee: string;
}

export function ForecastPanel({ regionCodeInsee }: ForecastPanelProps) {
  const [prevision, setPrevision] = useState<PredictionResponse | null>(null);
  const [erreur, setErreur] = useState<string | null>(null);
  const [chargement, setChargement] = useState(false);

  // Déclenchée par le bouton (pas automatique au montage) : POST /predict
  // déclenche potentiellement un calcul côté serveur, donc un geste explicite.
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

  // Calcule les positions (en %) de la valeur prédite et de son intervalle
  // de confiance sur une jauge horizontale, à partir d'une échelle max
  // légèrement au-dessus de la borne haute (marge de 15%).
  const echelleMax = prevision ? Math.max(prevision.intervalle_confiance_haut * 1.15, 10) : 0;
  const posBas = prevision ? (prevision.intervalle_confiance_bas / echelleMax) * 100 : 0;
  const posHaut = prevision ? (prevision.intervalle_confiance_haut / echelleMax) * 100 : 0;
  const posValeur = prevision ? (prevision.incidence_grippe_prevue / echelleMax) * 100 : 0;

  return (
    <div className="forecast-panel">
      <button type="button" className="forecast-bouton" onClick={demanderPrevision} disabled={chargement}>
        {chargement ? (
          <>
            <span className="spinner" aria-hidden="true" /> Calcul en cours…
          </>
        ) : (
          "Obtenir la prévision S+1"
        )}
      </button>

      {erreur && (
        <p role="alert" className="forecast-erreur">
          Prévision indisponible : {erreur}
          {/* 503 = pas de modèle en production (cf. backend/api_predict/main.py) : message explicite plutôt qu'une erreur générique. */}
          {erreur.includes("503") && " (aucun modèle en production pour l'instant)"}
        </p>
      )}

      {prevision && (
        <div data-testid="forecast-result" className="forecast-resultat">
          <div className="forecast-hero">
            <span className="forecast-hero-valeur">{prevision.incidence_grippe_prevue.toFixed(1)}</span>
            <span className="forecast-hero-unite">/ 100k</span>
          </div>
          <p className="forecast-sous-titre">
            Semaine {prevision.numero_semaine_iso_cible} ({prevision.annee_cible})
          </p>

          {/* Jauge visuelle : plage = intervalle de confiance, point = valeur prédite. */}
          <div className="forecast-meter" aria-hidden="true">
            <div className="forecast-meter-track">
              <div className="forecast-meter-plage" style={{ left: `${posBas}%`, width: `${Math.max(posHaut - posBas, 1)}%` }} />
              <div className="forecast-meter-point" style={{ left: `${posValeur}%` }} />
            </div>
          </div>
          <p className="forecast-intervalle">
            Intervalle indicatif : {prevision.intervalle_confiance_bas.toFixed(1)} – {prevision.intervalle_confiance_haut.toFixed(1)}
          </p>

          {/* Rappel explicite qu'il s'agit d'une prévision, pas d'une observation (cohérent avec le garde-fou du prompt agent). */}
          <span className="forecast-chip">Modèle {prevision.version_modele} · prévision, pas une observation</span>
        </div>
      )}
    </div>
  );
}
