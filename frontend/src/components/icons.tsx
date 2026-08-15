// Jeu d'icônes minimal, dessiné pour l'appli (pas de dépendance externe,
// pas d'emoji) : traits cohérents (largeur 1.6, coins arrondis) sur une
// grille 20x20, dans l'esprit des icônes des tableaux de bord de référence
// (Linear, Grafana, Vercel) plutôt que des pictogrammes décoratifs.
interface IconProps {
  className?: string;
}

// Style de trait partagé par la plupart des icônes ci-dessous (pas de
// remplissage, contour de couleur héritée du texte).
const traits = {
  fill: "none" as const,
  stroke: "currentColor",
  strokeWidth: 1.6,
  strokeLinecap: "round" as const,
  strokeLinejoin: "round" as const,
};

// Icône "tableau de bord" : 3 barres de hauteurs différentes (histogramme stylisé).
export function IconTableauDeBord({ className }: IconProps) {
  return (
    <svg width="18" height="18" viewBox="0 0 20 20" className={className} aria-hidden="true" {...traits}>
      <rect x="3" y="10.5" width="3.4" height="6.5" rx="0.6" />
      <rect x="8.3" y="6" width="3.4" height="11" rx="0.6" />
      <rect x="13.6" y="2.5" width="3.4" height="14.5" rx="0.6" />
    </svg>
  );
}

// Icône "assistant" : bulle de conversation.
export function IconAssistant({ className }: IconProps) {
  return (
    <svg width="18" height="18" viewBox="0 0 20 20" className={className} aria-hidden="true" {...traits}>
      <path d="M3 6.2A2.7 2.7 0 0 1 5.7 3.5h8.6A2.7 2.7 0 0 1 17 6.2v4.6a2.7 2.7 0 0 1-2.7 2.7H9.4l-3.9 3v-3H5.7A2.7 2.7 0 0 1 3 10.8V6.2Z" />
    </svg>
  );
}

// Icône "supervision" : courbe de tendance (comme un graphique de monitoring).
export function IconSupervision({ className }: IconProps) {
  return (
    <svg width="18" height="18" viewBox="0 0 20 20" className={className} aria-hidden="true" {...traits}>
      <path d="M2.5 11h2.8l1.8-6.4L9.8 16l2.2-9.6 1.3 4.6h3.2" />
    </svg>
  );
}

// Icône "lien externe" : flèche sortant d'un carré, utilisée pour les liens
// vers Grafana/Prometheus (SupervisionPanel).
export function IconExterne({ className }: IconProps) {
  return (
    <svg width="13" height="13" viewBox="0 0 14 14" className={className} aria-hidden="true" fill="none" stroke="currentColor" strokeWidth={1.5} strokeLinecap="round" strokeLinejoin="round">
      <path d="M5.5 2.5H2.5a1 1 0 0 0-1 1v8a1 1 0 0 0 1 1h8a1 1 0 0 0 1-1v-3" />
      <path d="M8 2h4v4" />
      <path d="M6.5 7.5 12 2" />
    </svg>
  );
}

// Icône "envoyer" (avion en papier) : bouton d'envoi du chat.
export function IconEnvoyer({ className }: IconProps) {
  return (
    <svg width="15" height="15" viewBox="0 0 16 16" className={className} aria-hidden="true" fill="none" stroke="currentColor" strokeWidth={1.6} strokeLinecap="round" strokeLinejoin="round">
      <path d="M14 2 6.5 9.5" />
      <path d="M14 2 9.5 14l-3-4.5L2 6.5 14 2Z" />
    </svg>
  );
}
