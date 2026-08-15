import type { ComponentType } from "react";
import { useLayoutEffect, useRef, useState } from "react";
import "./Tabs.css";

// Définition d'un onglet : identifiant, libellé affiché, icône optionnelle.
export interface TabDef {
  id: string;
  label: string;
  Icone?: ComponentType<{ className?: string }>;
}

interface TabsProps {
  tabs: TabDef[];
  actif: string;
  onChanger: (id: string) => void;
}

export function Tabs({ tabs, actif, onChanger }: TabsProps) {
  // Référence vers chaque bouton d'onglet (par id), pour pouvoir lire sa
  // position réelle dans le DOM (offsetTop/offsetHeight).
  const refs = useRef<Record<string, HTMLButtonElement | null>>({});
  // Position/hauteur de l'indicateur visuel (barre qui suit l'onglet actif).
  const [indicateur, setIndicateur] = useState({ top: 0, height: 0 });

  // Recalcule la position de l'indicateur à chaque changement d'onglet actif
  // (ou de liste d'onglets) — useLayoutEffect plutôt que useEffect pour
  // éviter un flash visuel (mesure avant le rendu visible à l'écran).
  useLayoutEffect(() => {
    const el = refs.current[actif];
    if (el) setIndicateur({ top: el.offsetTop, height: el.offsetHeight });
  }, [actif, tabs]);

  return (
    <nav className="tabs" role="tablist" aria-label="Sections ÉpiScope" aria-orientation="vertical">
      {/* Barre animée (translateY via CSS) qui suit l'onglet actif. */}
      <span className="tabs-indicateur" style={{ transform: `translateY(${indicateur.top}px)`, height: indicateur.height }} aria-hidden="true" />
      {tabs.map((tab) => {
        const Icone = tab.Icone;
        return (
          <button
            key={tab.id}
            ref={(el) => {
              // Enregistre la référence DOM de ce bouton, pour la mesure ci-dessus.
              refs.current[tab.id] = el;
            }}
            type="button"
            role="tab"
            id={`tab-${tab.id}`}
            aria-selected={tab.id === actif}
            aria-controls={`panel-${tab.id}`}
            className={`tabs-item${tab.id === actif ? " tabs-item--actif" : ""}`}
            onClick={() => onChanger(tab.id)}
          >
            {Icone && <Icone className="tabs-icone" />}
            {tab.label}
          </button>
        );
      })}
    </nav>
  );
}
