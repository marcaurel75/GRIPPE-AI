import { afterEach, describe, expect, it, vi } from "vitest";
import { envoyerMessageAgent, recupererIndicateurs, recupererPrevision } from "../client";

afterEach(() => {
  // Retire le mock global de `fetch` après chaque test, pour ne pas
  // affecter les tests suivants.
  vi.unstubAllGlobals();
});

describe("client API", () => {
  it("recupererIndicateurs appelle /data/indicateurs avec la clé API et la région en query", async () => {
    // Remplace `fetch` par un mock qui renvoie toujours une page vide.
    const fetchMock = vi.fn().mockResolvedValue({ ok: true, json: async () => ({ page: 1, page_size: 8, total: 0, resultats: [] }) } as Response);
    vi.stubGlobal("fetch", fetchMock);

    await recupererIndicateurs("75");

    // Vérifie l'URL et les en-têtes effectivement envoyés par le client.
    const [url, options] = fetchMock.mock.calls[0];
    expect(String(url)).toContain("/data/indicateurs");
    expect(String(url)).toContain("region=75");
    expect((options.headers as Record<string, string>)["X-API-Key"]).toBeTruthy();
  });

  it("recupererPrevision envoie une requête POST avec le code région dans le corps", async () => {
    const fetchMock = vi.fn().mockResolvedValue({
      ok: true,
      json: async () => ({
        region_code_insee: "75",
        annee_cible: 2026,
        numero_semaine_iso_cible: 6,
        incidence_grippe_prevue: 10,
        intervalle_confiance_bas: 5,
        intervalle_confiance_haut: 15,
        version_modele: "v-test",
      }),
    } as Response);
    vi.stubGlobal("fetch", fetchMock);

    await recupererPrevision("75");

    const [url, options] = fetchMock.mock.calls[0];
    expect(String(url)).toContain("/predict");
    expect(options.method).toBe("POST");
    expect(JSON.parse(options.body as string)).toEqual({ region_code_insee: "75" });
  });

  it("envoyerMessageAgent lève une ApiError lisible quand l'API répond en erreur", async () => {
    // Simule une réponse HTTP 401 (clé API invalide) — vérifie que
    // l'erreur levée par le client contient bien le code de statut.
    vi.stubGlobal("fetch", vi.fn().mockResolvedValue({ ok: false, status: 401, text: async () => "Clé API invalide" } as Response));

    await expect(envoyerMessageAgent("question")).rejects.toThrow(/401/);
  });
});
