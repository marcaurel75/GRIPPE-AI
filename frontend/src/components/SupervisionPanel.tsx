import { useEffect, useState } from "react";
import { API_AGENT_URL, API_DATA_URL, API_PREDICT_URL, verifierSante } from "../api/client";
import { IconExterne } from "./icons";
import "./SupervisionPanel.css";

interface Service {
  id: string;
  nom: string;
  url: string;
  competence: string;
}

// Les 3 services backend à surveiller, avec la compétence RNCP associée.
const SERVICES: Service[] = [
  { id: "data", nom: "API /data", url: API_DATA_URL, competence: "C5" },
  { id: "predict", nom: "API /predict", url: API_PREDICT_URL, competence: "C9" },
  { id: "agent", nom: "API agent", url: API_AGENT_URL, competence: "C10" },
];

// Liens externes vers les outils de supervision (conteneurs séparés, C20).
const LIENS_EXTERNES = [
  { nom: "Grafana", url: "http://localhost:3001", description: "Tableaux de bord requêtes/erreurs/latence par service" },
  { nom: "Prometheus", url: "http://localhost:9090", description: "Métriques brutes et règles d'alerte" },
];

type Etat = "verification" | "ok" | "indisponible";

export function SupervisionPanel() {
  // État de chaque service, initialisé à "verification" pour tous.
  const [etats, setEtats] = useState<Record<string, Etat>>(() => Object.fromEntries(SERVICES.map((s) => [s.id, "verification"])));

  useEffect(() => {
    // Empêche une mise à jour d'état après démontage du composant (évite un
    // avertissement React si le composant disparaît pendant un appel en cours).
    let annule = false;

    async function verifierTout() {
      // Vérifie les 3 services en parallèle plutôt que séquentiellement.
      const resultats = await Promise.all(
        SERVICES.map(async (s) => [s.id, (await verifierSante(s.url)) ? "ok" : "indisponible"] as const),
      );
      if (!annule) setEtats(Object.fromEntries(resultats));
    }

    verifierTout();
    // Revérifie automatiquement toutes les 15 secondes.
    const intervalle = setInterval(verifierTout, 15000);
    return () => {
      annule = true;
      clearInterval(intervalle);
    };
  }, []);

  return (
    <div className="supervision">
      <div className="supervision-grille">
        {SERVICES.map((s) => {
          const etat = etats[s.id] ?? "verification";
          return (
            <div key={s.id} className={`supervision-carte supervision-carte--${etat}`}>
              <div className="supervision-statut">
                <span className={`supervision-point supervision-point--${etat}`} aria-hidden="true" />
                <span className="supervision-libelle">
                  {etat === "verification" && "Vérification…"}
                  {etat === "ok" && "Opérationnel"}
                  {etat === "indisponible" && "Indisponible"}
                </span>
              </div>
              <p className="supervision-nom">{s.nom}</p>
              <p className="supervision-competence">{s.competence}</p>
            </div>
          );
        })}
      </div>

      <div className="supervision-liens">
        {LIENS_EXTERNES.map((lien) => (
          <a key={lien.nom} href={lien.url} target="_blank" rel="noreferrer" className="supervision-lien">
            <span className="supervision-lien-nom">
              {lien.nom}
              <IconExterne />
            </span>
            <span className="supervision-lien-description">{lien.description}</span>
          </a>
        ))}
      </div>
    </div>
  );
}
