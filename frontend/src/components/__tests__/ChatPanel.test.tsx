import { render, screen, waitFor } from "@testing-library/react";
import userEvent from "@testing-library/user-event";
import { afterEach, describe, expect, it, vi } from "vitest";
import { ChatPanel } from "../ChatPanel";
import type { ChatResponse } from "../../api/types";

afterEach(() => {
  vi.unstubAllGlobals();
});

describe("ChatPanel", () => {
  it("envoie la question et affiche la réponse de l'agent", async () => {
    const reponse: ChatResponse = {
      question: "Comment se faire vacciner ?",
      intention: "conseil",
      region_code_insee: null,
      reponse: "Voici les modalités de vaccination.",
      routage_log: [{ noeud: "classify_intent", decision: "conseil", details: {} }],
      conversation_id: "conv-test",
    };
    vi.stubGlobal("fetch", vi.fn().mockResolvedValue({ ok: true, json: async () => reponse } as Response));

    render(<ChatPanel />);
    await userEvent.type(screen.getByLabelText(/votre question/i), "Comment se faire vacciner ?");
    await userEvent.click(screen.getByRole("button", { name: /envoyer/i }));

    // Vérifie à la fois la réponse de l'agent, le message utilisateur affiché,
    // et le journal de routage replié en bas du panneau.
    await waitFor(() => expect(screen.getByText(/Voici les modalités de vaccination/)).toBeInTheDocument());
    expect(screen.getByText(/Comment se faire vacciner \?/)).toBeInTheDocument();
    expect(screen.getByText(/classify_intent → conseil/)).toBeInTheDocument();
  });

  it("n'envoie rien si le champ est vide", async () => {
    const fetchMock = vi.fn();
    vi.stubGlobal("fetch", fetchMock);

    render(<ChatPanel />);
    // Clique sur "Envoyer" sans avoir tapé de question : aucun appel réseau ne doit partir.
    await userEvent.click(screen.getByRole("button", { name: /envoyer/i }));

    expect(fetchMock).not.toHaveBeenCalled();
  });

  it("réutilise le conversation_id reçu pour le message suivant (mémoire multi-tours)", async () => {
    const premiereReponse: ChatResponse = {
      question: "Incidence en Île-de-France ?",
      intention: "donnees",
      region_code_insee: "11",
      reponse: "12 cas pour 100 000 habitants.",
      routage_log: [],
      conversation_id: "conv-abc",
    };
    const deuxiemeReponse: ChatResponse = {
      ...premiereReponse,
      question: "Et un risque à signaler ?",
      reponse: "Non, l'activité reste faible.",
    };
    // Deux réponses successives simulées, une par appel fetch.
    const fetchMock = vi
      .fn()
      .mockResolvedValueOnce({ ok: true, json: async () => premiereReponse } as Response)
      .mockResolvedValueOnce({ ok: true, json: async () => deuxiemeReponse } as Response);
    vi.stubGlobal("fetch", fetchMock);

    render(<ChatPanel />);
    const input = screen.getByLabelText(/votre question/i);
    const bouton = screen.getByRole("button", { name: /envoyer/i });

    await userEvent.type(input, "Incidence en Île-de-France ?");
    await userEvent.click(bouton);
    await waitFor(() => expect(screen.getByText(/12 cas pour 100 000/)).toBeInTheDocument());

    await userEvent.type(input, "Et un risque à signaler ?");
    await userEvent.click(bouton);
    await waitFor(() => expect(screen.getByText(/l'activité reste faible/)).toBeInTheDocument());

    // Le premier appel n'a pas de conversation_id (nouvelle conversation),
    // le second réutilise celui renvoyé par le premier appel.
    const [, optionsPremierAppel] = fetchMock.mock.calls[0];
    const [, optionsDeuxiemeAppel] = fetchMock.mock.calls[1];
    expect(JSON.parse(optionsPremierAppel.body as string).conversation_id).toBeNull();
    expect(JSON.parse(optionsDeuxiemeAppel.body as string).conversation_id).toBe("conv-abc");
  });
});
