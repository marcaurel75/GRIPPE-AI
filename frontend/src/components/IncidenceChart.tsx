import { useEffect, useState } from "react";
import { CartesianGrid, Line, LineChart, ResponsiveContainer, Tooltip, XAxis, YAxis } from "recharts";
import { recupererIndicateurs } from "../api/client";
import type { IndicateurHebdo } from "../api/types";

interface IncidenceChartProps {
  regionCodeInsee: string;
}

export function IncidenceChart({ regionCodeInsee }: IncidenceChartProps) {
  const [donnees, setDonnees] = useState<IndicateurHebdo[]>([]);
  const [erreur, setErreur] = useState<string | null>(null);
  const [chargement, setChargement] = useState(true);

  useEffect(() => {
    setChargement(true);
    setErreur(null);
    recupererIndicateurs(regionCodeInsee)
      .then((page) => setDonnees(page.resultats))
      .catch((e: unknown) => setErreur(e instanceof Error ? e.message : "Erreur inconnue"))
      .finally(() => setChargement(false));
  }, [regionCodeInsee]);

  if (chargement) return <p>Chargement des données d'incidence…</p>;
  if (erreur) return <p role="alert">Impossible de récupérer les données d'incidence : {erreur}</p>;
  if (donnees.length === 0) return <p>Aucune donnée d'incidence disponible pour cette région.</p>;

  const pointsGraphique = donnees.map((d) => ({
    semaine: `S${d.numero_semaine_iso}/${d.annee}`,
    incidence: d.incidence_grippe_sentinelles,
  }));

  return (
    <div data-testid="incidence-chart" style={{ width: "100%", height: 260 }}>
      <ResponsiveContainer>
        <LineChart data={pointsGraphique}>
          <CartesianGrid strokeDasharray="3 3" />
          <XAxis dataKey="semaine" fontSize={11} />
          <YAxis fontSize={11} label={{ value: "Incidence / 100k", angle: -90, position: "insideLeft", fontSize: 11 }} />
          <Tooltip />
          <Line type="monotone" dataKey="incidence" stroke="#2f6fed" name="Incidence grippe (observée)" dot />
        </LineChart>
      </ResponsiveContainer>
    </div>
  );
}
