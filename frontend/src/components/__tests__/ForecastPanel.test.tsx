import { render, screen, waitFor } from "@testing-library/react";
import userEvent from "@testing-library/user-event";
import { afterEach, describe, expect, it, vi } from "vitest";
import { ForecastPanel } from "../ForecastPanel";
import type { PredictionResponse } from "../../api/types";

afterEach(() => {
  vi.unstubAllGlobals();
});

describe("ForecastPanel", () => {
  it("affiche la prévision retournée par l'API /predict", async () => {
    const prevision: PredictionResponse = {
      region_code_insee: "75",
      annee_cible: 2026,
      numero_semaine_iso_cible: 6,
      incidence_grippe_prevue: 123.4,
      intervalle_confiance_bas: 100.0,
      intervalle_confiance_haut: 150.0,
      version_modele: "v-test",
    };
    vi.stubGlobal("fetch", vi.fn().mockResolvedValue({ ok: true, json: async () => prevision } as Response));

    render(<ForecastPanel regionCodeInsee="75" />);
    // Le composant n'appelle l'API qu'au clic (bouton "Obtenir la prévision"), pas au montage.
    await userEvent.click(screen.getByRole("button", { name: /obtenir la prévision/i }));

    await waitFor(() => expect(screen.getByTestId("forecast-result")).toBeInTheDocument());
    expect(screen.getByText(/123\.4/)).toBeInTheDocument();
    expect(screen.getByText(/v-test/)).toBeInTheDocument();
  });

  it("affiche un message clair quand aucun modèle n'est en production (503)", async () => {
    vi.stubGlobal(
      "fetch",
      vi.fn().mockResolvedValue({ ok: false, status: 503, text: async () => "pas de modèle en production" } as Response),
    );

    render(<ForecastPanel regionCodeInsee="75" />);
    await userEvent.click(screen.getByRole("button", { name: /obtenir la prévision/i }));

    // Vérifie que le message d'erreur affiché est bien enrichi pour le cas 503 (pas un message générique).
    await waitFor(() => expect(screen.getByRole("alert")).toBeInTheDocument());
    expect(screen.getByRole("alert").textContent).toMatch(/aucun modèle en production/i);
  });
});
