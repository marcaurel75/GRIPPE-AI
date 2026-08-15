import { useState } from "react";
import "./App.css";
import { ChatPanel } from "./components/ChatPanel";
import { ForecastPanel } from "./components/ForecastPanel";
import { IconAssistant, IconSupervision, IconTableauDeBord } from "./components/icons";
import { IncidenceChart } from "./components/IncidenceChart";
import { RegionGrid } from "./components/RegionGrid";
import { SupervisionPanel } from "./components/SupervisionPanel";
import { Tabs, type TabDef } from "./components/Tabs";
import { REGIONS } from "./data/regions";

// Définition des 3 onglets de l'application (navigation dans la barre latérale).
const ONGLETS: TabDef[] = [
  { id: "tableau-de-bord", label: "Tableau de bord", Icone: IconTableauDeBord },
  { id: "assistant", label: "Assistant", Icone: IconAssistant },
  { id: "supervision", label: "Supervision", Icone: IconSupervision },
];

// Titre affiché dans l'en-tête pour chaque onglet (sauf tableau de bord, qui
// affiche plutôt le nom de la région sélectionnée — voir plus bas).
const TITRES: Record<string, string> = {
  "tableau-de-bord": "Tableau de bord",
  assistant: "Assistant",
  supervision: "Supervision",
};

function App() {
  // Région actuellement sélectionnée (partagée entre carte, courbe et prévision).
  const [regionSelectionnee, setRegionSelectionnee] = useState(REGIONS[0].code_insee);
  // Onglet actif (tableau de bord / assistant / supervision).
  const [ongletActif, setOngletActif] = useState(ONGLETS[0].id);
  // Nom lisible de la région sélectionnée, pour l'affichage dans l'en-tête.
  const nomRegion = REGIONS.find((r) => r.code_insee === regionSelectionnee)?.nom ?? regionSelectionnee;

  return (
    <div className="app-shell">
      <aside className="app-sidebar">
        <div className="app-brand">
          <span className="app-brand-mark" aria-hidden="true">
            É
          </span>
          <div className="app-brand-texte">
            <p className="app-brand-nom">ÉpiScope</p>
            <p className="app-brand-sous">Surveillance grippe</p>
          </div>
        </div>

        <Tabs tabs={ONGLETS} actif={ongletActif} onChanger={setOngletActif} />

        <div className="app-sidebar-pied">
          <span className="app-live-dot" aria-hidden="true" />
          <span>Données en direct</span>
        </div>
      </aside>

      <div className="app-contenu">
        <header className="app-header">
          {/* Sur le tableau de bord, l'en-tête affiche la région ; ailleurs, le titre de l'onglet. */}
          <p className="app-eyebrow">{ongletActif === "tableau-de-bord" ? "Région sélectionnée" : "Section"}</p>
          <h1>{ongletActif === "tableau-de-bord" ? nomRegion : TITRES[ongletActif]}</h1>
        </header>

        <main className="app-panels">
          {/* Les 3 panneaux sont toujours montés (pas de démontage/remontage
              au changement d'onglet) — `hidden` masque simplement celui qui
              n'est pas actif, pour préserver leur état interne (ex : conversation du chat). */}
          <section
            id="panel-tableau-de-bord"
            role="tabpanel"
            aria-labelledby="tab-tableau-de-bord"
            hidden={ongletActif !== "tableau-de-bord"}
            className="app-panel"
          >
            <div className="app-layout">
              <section aria-label="Sélection de région" className="app-card app-card--carte">
                <h2>Carte régionale</h2>
                <RegionGrid regionSelectionnee={regionSelectionnee} onSelectionner={setRegionSelectionnee} />
              </section>

              <section aria-label="Courbe d'incidence" className="app-card app-card--courbe">
                <h2>Incidence observée</h2>
                <IncidenceChart regionCodeInsee={regionSelectionnee} />
              </section>

              <section aria-label="Prévision" className="app-card app-card--prevision">
                <h2>Prévision (modèle ÉpiScope)</h2>
                <ForecastPanel regionCodeInsee={regionSelectionnee} />
              </section>
            </div>
          </section>

          <section
            id="panel-assistant"
            role="tabpanel"
            aria-labelledby="tab-assistant"
            hidden={ongletActif !== "assistant"}
            className="app-panel"
          >
            <section aria-label="Assistant conversationnel" className="app-card app-card--chat">
              <ChatPanel />
            </section>
          </section>

          <section
            id="panel-supervision"
            role="tabpanel"
            aria-labelledby="tab-supervision"
            hidden={ongletActif !== "supervision"}
            className="app-panel"
          >
            <section aria-label="Supervision">
              <SupervisionPanel />
            </section>
          </section>
        </main>
      </div>
    </div>
  );
}

export default App;
