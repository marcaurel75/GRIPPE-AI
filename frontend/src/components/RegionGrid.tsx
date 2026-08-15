import { POSITION_GRILLE, REGIONS } from "../data/regions";
import "./RegionGrid.css";

interface RegionGridProps {
  regionSelectionnee: string;
  onSelectionner: (codeInsee: string) => void;
}

export function RegionGrid({ regionSelectionnee, onSelectionner }: RegionGridProps) {
  return (
    <div className="region-grid" role="group" aria-label="Carte régionale (sélection de région)">
      {REGIONS.map((region) => {
        // Position de la tuile dans la grille CSS (voir data/regions.ts) ;
        // [0, 0] par défaut si une région n'a pas de position définie.
        const [ligne, colonne] = POSITION_GRILLE[region.code_insee] ?? [0, 0];
        const estSelectionnee = region.code_insee === regionSelectionnee;
        return (
          <button
            key={region.code_insee}
            type="button"
            className={`region-tuile${estSelectionnee ? " region-tuile--selectionnee" : ""}`}
            style={{ gridRow: ligne + 1, gridColumn: colonne + 1 }}
            onClick={() => onSelectionner(region.code_insee)}
            aria-pressed={estSelectionnee}
          >
            {region.nom}
          </button>
        );
      })}
    </div>
  );
}
