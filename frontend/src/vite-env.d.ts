/// <reference types="vite/client" />

// Déclare le typage des variables d'environnement VITE_* (préfixe requis par
// Vite pour qu'elles soient exposées au code client) — sans ce fichier,
// `import.meta.env.VITE_API_DATA_URL` etc. seraient typés `any`.
interface ImportMetaEnv {
  readonly VITE_API_DATA_URL: string;
  readonly VITE_API_PREDICT_URL: string;
  readonly VITE_API_AGENT_URL: string;
  readonly VITE_API_KEY: string;
}

interface ImportMeta {
  readonly env: ImportMetaEnv;
}
