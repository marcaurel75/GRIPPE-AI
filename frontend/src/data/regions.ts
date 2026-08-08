// 13 régions métropolitaines, mêmes codes INSEE que
// data_pipeline/reference/regions.json (source : geo.api.gouv.fr — voir ce
// fichier pour la provenance). Dupliqué ici côté frontend car c'est un
// référentiel statique, public, qui ne change pas.
export interface Region {
  code_insee: string;
  nom: string;
}

export const REGIONS: Region[] = [
  { code_insee: "11", nom: "Île-de-France" },
  { code_insee: "24", nom: "Centre-Val de Loire" },
  { code_insee: "27", nom: "Bourgogne-Franche-Comté" },
  { code_insee: "28", nom: "Normandie" },
  { code_insee: "32", nom: "Hauts-de-France" },
  { code_insee: "44", nom: "Grand Est" },
  { code_insee: "52", nom: "Pays de la Loire" },
  { code_insee: "53", nom: "Bretagne" },
  { code_insee: "75", nom: "Nouvelle-Aquitaine" },
  { code_insee: "76", nom: "Occitanie" },
  { code_insee: "84", nom: "Auvergne-Rhône-Alpes" },
  { code_insee: "93", nom: "Provence-Alpes-Côte d'Azur" },
  { code_insee: "94", nom: "Corse" },
];

// Position approximative (ligne, colonne) pour un affichage en grille qui
// évoque grossièrement la géographie de la France métropolitaine — une
// simplification assumée plutôt qu'une carte SVG précise (voir
// docs/architecture.md pour la justification de ce choix de portée).
export const POSITION_GRILLE: Record<string, [number, number]> = {
  "32": [0, 2], // Hauts-de-France (nord)
  "28": [1, 1], // Normandie
  "11": [1, 2], // Île-de-France
  "44": [1, 3], // Grand Est
  "53": [2, 0], // Bretagne
  "52": [2, 1], // Pays de la Loire
  "24": [2, 2], // Centre-Val de Loire
  "27": [2, 3], // Bourgogne-Franche-Comté
  "75": [3, 1], // Nouvelle-Aquitaine
  "84": [3, 3], // Auvergne-Rhône-Alpes
  "76": [4, 2], // Occitanie
  "93": [4, 3], // Provence-Alpes-Côte d'Azur
  "94": [5, 4], // Corse
};
