import { useEffect, useState } from "react";
import { Area, AreaChart, CartesianGrid, ResponsiveContainer, Tooltip, type TooltipContentProps, XAxis, YAxis } from "recharts";
import { recupererIndicateurs } from "../api/client";
import type { IndicateurHebdo } from "../api/types";
import "./IncidenceChart.css";

interface IncidenceChartProps {
  regionCodeInsee: string;
}

// Contenu personnalisé de l'infobulle Recharts, affiché au survol d'un point.
function TooltipIncidence({ active, payload, label }: TooltipContentProps) {
  // `active` est faux quand la souris n'est pas sur le graphique : ne rien afficher.
  if (!active || !payload?.length) return null;
  const valeur = payload[0]?.value;
  return (
    <div className="incidence-tooltip">
      <span className="incidence-tooltip-cle" aria-hidden="true" />
      <div>
        <p className="incidence-tooltip-valeur">{typeof valeur === "number" ? valeur.toFixed(1) : "—"} / 100k</p>
        <p className="incidence-tooltip-label">{label}</p>
      </div>
    </div>
  );
}

export function IncidenceChart({ regionCodeInsee }: IncidenceChartProps) {
  const [donnees, setDonnees] = useState<IndicateurHebdo[]>([]);
  const [erreur, setErreur] = useState<string | null>(null);
  const [chargement, setChargement] = useState(true);

  // Recharge les données à chaque changement de région sélectionnée.
  useEffect(() => {
    setChargement(true);
    setErreur(null);
    recupererIndicateurs(regionCodeInsee)
      .then((page) => setDonnees(page.resultats))
      .catch((e: unknown) => setErreur(e instanceof Error ? e.message : "Erreur inconnue"))
      .finally(() => setChargement(false));
  }, [regionCodeInsee]);

  // Trois états d'affichage successifs : chargement, erreur, ou données.
  if (chargement) {
    return (
      <div className="incidence-skeleton" role="status" aria-label="Chargement des données d'incidence">
        <span className="incidence-skeleton-bar" />
      </div>
    );
  }
  if (erreur)
    return (
      <p role="alert" className="etat-erreur">
        Impossible de récupérer les données d'incidence : {erreur}
      </p>
    );
  if (donnees.length === 0) return <p className="etat-vide">Aucune donnée d'incidence disponible pour cette région.</p>;

  // L'API renvoie les semaines les plus récentes en premier (page 1 = dernières
  // connues) ; on les remet en ordre chronologique pour la courbe.
  const pointsGraphique = [...donnees]
    .reverse()
    .map((d) => ({
      semaine: `S${d.numero_semaine_iso}/${d.annee}`,
      incidence: d.incidence_grippe_sentinelles,
    }));

  return (
    <div data-testid="incidence-chart" className="incidence-chart">
      <ResponsiveContainer width="100%" height={260}>
        <AreaChart data={pointsGraphique} margin={{ top: 8, right: 8, left: -12, bottom: 0 }}>
          {/* Dégradé utilisé pour le remplissage sous la courbe (opaque en
              haut, transparent en bas). */}
          <defs>
            <linearGradient id="incidenceWash" x1="0" y1="0" x2="0" y2="1">
              <stop offset="0%" stopColor="var(--chart-series-1)" stopOpacity={0.22} />
              <stop offset="100%" stopColor="var(--chart-series-1)" stopOpacity={0} />
            </linearGradient>
          </defs>
          <CartesianGrid vertical={false} stroke="var(--chart-grid)" />
          <XAxis
            dataKey="semaine"
            tick={{ fill: "var(--chart-muted)", fontSize: 11 }}
            tickLine={false}
            axisLine={{ stroke: "var(--chart-baseline)" }}
          />
          <YAxis
            tick={{ fill: "var(--chart-muted)", fontSize: 11 }}
            tickLine={false}
            axisLine={false}
            width={36}
            label={{ value: "Incidence / 100k", angle: -90, position: "insideLeft", fill: "var(--chart-muted)", fontSize: 11 }}
          />
          <Tooltip content={TooltipIncidence} cursor={{ stroke: "var(--chart-baseline)", strokeWidth: 1 }} />
          <Area
            type="monotone"
            dataKey="incidence"
            name="Incidence grippe (observée)"
            stroke="var(--chart-series-1)"
            strokeWidth={2}
            fill="url(#incidenceWash)"
            dot={{ r: 4, strokeWidth: 2, stroke: "var(--chart-surface)", fill: "var(--chart-series-1)" }}
            activeDot={{ r: 6, strokeWidth: 2, stroke: "var(--chart-surface)", fill: "var(--chart-series-1)" }}
            animationDuration={700}
            animationEasing="ease-out"
          />
        </AreaChart>
      </ResponsiveContainer>
    </div>
  );
}
