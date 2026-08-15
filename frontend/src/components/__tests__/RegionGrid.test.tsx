import { render, screen } from "@testing-library/react";
import userEvent from "@testing-library/user-event";
import { describe, expect, it, vi } from "vitest";
import { RegionGrid } from "../RegionGrid";

describe("RegionGrid", () => {
  it("affiche les 13 régions métropolitaines", () => {
    render(<RegionGrid regionSelectionnee="75" onSelectionner={() => {}} />);
    expect(screen.getAllByRole("button")).toHaveLength(13);
    expect(screen.getByText("Nouvelle-Aquitaine")).toBeInTheDocument();
  });

  it("marque la région sélectionnée comme pressée", () => {
    render(<RegionGrid regionSelectionnee="53" onSelectionner={() => {}} />);
    // aria-pressed reflète l'état sélectionné/non sélectionné de chaque bouton.
    expect(screen.getByRole("button", { name: "Bretagne" })).toHaveAttribute("aria-pressed", "true");
    expect(screen.getByRole("button", { name: "Corse" })).toHaveAttribute("aria-pressed", "false");
  });

  it("appelle onSelectionner avec le code région au clic", async () => {
    const onSelectionner = vi.fn();
    render(<RegionGrid regionSelectionnee="75" onSelectionner={onSelectionner} />);
    await userEvent.click(screen.getByRole("button", { name: "Bretagne" }));
    expect(onSelectionner).toHaveBeenCalledWith("53");
  });
});
