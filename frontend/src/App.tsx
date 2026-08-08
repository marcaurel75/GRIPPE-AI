import { useState } from "react";
import "./App.css";
import { ChatPanel } from "./components/ChatPanel";
import { ForecastPanel } from "./components/ForecastPanel";
import { IncidenceChart } from "./components/IncidenceChart";
import { RegionGrid } from "./components/RegionGrid";
import { REGIONS } from "./data/regions";

function App() {
  const [regionSelectionnee, setRegionSelectionnee] = useState(REGIONS[0].code_insee);
  const nomRegion = REGIONS.find((r) => r.code_insee === regionSelectionnee)?.nom ?? regionSelectionnee;

  return (
    <div className="app">
      <header>
        <h1>ÉpiScope</h1>
        <p>Surveillance et prévision de la grippe saisonnière — {nomRegion}</p>
      </header>

      <main className="app-layout">
        <section aria-label="Sélection de région">
          <h2>Carte régionale</h2>
          <RegionGrid regionSelectionnee={regionSelectionnee} onSelectionner={setRegionSelectionnee} />
        </section>

        <section aria-label="Courbe d'incidence">
          <h2>Incidence observée</h2>
          <IncidenceChart regionCodeInsee={regionSelectionnee} />
        </section>

        <section aria-label="Prévision">
          <h2>Prévision (modèle ÉpiScope)</h2>
          <ForecastPanel regionCodeInsee={regionSelectionnee} />
        </section>

        <section aria-label="Assistant conversationnel">
          <h2>Assistant</h2>
          <ChatPanel />
        </section>
      </main>
    </div>
  );
}

export default App;
