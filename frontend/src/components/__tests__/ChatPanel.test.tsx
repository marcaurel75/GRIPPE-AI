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
    };
    vi.stubGlobal("fetch", vi.fn().mockResolvedValue({ ok: true, json: async () => reponse } as Response));

    render(<ChatPanel />);
    await userEvent.type(screen.getByLabelText(/votre question/i), "Comment se faire vacciner ?");
    await userEvent.click(screen.getByRole("button", { name: /envoyer/i }));

    await waitFor(() => expect(screen.getByText(/Voici les modalités de vaccination/)).toBeInTheDocument());
    expect(screen.getByText(/Comment se faire vacciner \?/)).toBeInTheDocument();
    expect(screen.getByText(/classify_intent → conseil/)).toBeInTheDocument();
  });

  it("n'envoie rien si le champ est vide", async () => {
    const fetchMock = vi.fn();
    vi.stubGlobal("fetch", fetchMock);

    render(<ChatPanel />);
    await userEvent.click(screen.getByRole("button", { name: /envoyer/i }));

    expect(fetchMock).not.toHaveBeenCalled();
  });
});
