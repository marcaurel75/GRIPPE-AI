import { render, screen, waitFor } from "@testing-library/react";
import { afterEach, describe, expect, it, vi } from "vitest";
import { IncidenceChart } from "../IncidenceChart";
import type { PageIndicateurHebdo } from "../../api/types";

afterEach(() => {
  vi.unstubAllGlobals();
});

// Construit une page d'indicateurs factice (2 semaines), utilisée par le test "succès".
function pageFactice(): PageIndicateurHebdo {
  return {
    page: 1,
    page_size: 8,
    total: 2,
    resultats: [
      {
        region_code_insee: "75",
        region_nom: "Nouvelle-Aquitaine",
        annee: 2026,
        numero_semaine_iso: 1,
        date_debut_semaine: "2026-01-01",
        date_fin_semaine: "2026-01-07",
        incidence_grippe_sentinelles: 50,
        incidence_ira_sentinelles: null,
        incidence_gastro_sentinelles: null,
        taux_passages_urgences_grippe: null,
        taux_actes_sos_medecins_grippe: null,
        taux_passages_urgences_ira: null,
        taux_actes_sos_medecins_ira: null,
        taux_passages_urgences_gastro: null,
        taux_actes_sos_medecins_gastro: null,
        temperature_moyenne: null,
        humidite_moyenne: null,
        part_academies_en_vacances: null,
      },
      {
        region_code_insee: "75",
        region_nom: "Nouvelle-Aquitaine",
        annee: 2026,
        numero_semaine_iso: 2,
        date_debut_semaine: "2026-01-08",
        date_fin_semaine: "2026-01-14",
        incidence_grippe_sentinelles: 80,
        incidence_ira_sentinelles: null,
        incidence_gastro_sentinelles: null,
        taux_passages_urgences_grippe: null,
        taux_actes_sos_medecins_grippe: null,
        taux_passages_urgences_ira: null,
        taux_actes_sos_medecins_ira: null,
        taux_passages_urgences_gastro: null,
        taux_actes_sos_medecins_gastro: null,
        temperature_moyenne: null,
        humidite_moyenne: null,
        part_academies_en_vacances: null,
      },
    ],
  };
}

describe("IncidenceChart", () => {
  it("affiche le graphique une fois les données récupérées", async () => {
    vi.stubGlobal(
      "fetch",
      vi.fn().mockResolvedValue({ ok: true, json: async () => pageFactice() } as Response),
    );

    render(<IncidenceChart regionCodeInsee="75" />);

    // attend la fin du chargement asynchrone (useEffect + fetch) avant de vérifier le rendu.
    await waitFor(() => expect(screen.getByTestId("incidence-chart")).toBeInTheDocument());
  });

  it("affiche un message d'erreur si l'API échoue", async () => {
    vi.stubGlobal(
      "fetch",
      vi.fn().mockResolvedValue({ ok: false, status: 401, text: async () => "Clé API invalide" } as Response),
    );

    render(<IncidenceChart regionCodeInsee="75" />);

    await waitFor(() => expect(screen.getByRole("alert")).toBeInTheDocument());
  });
});
