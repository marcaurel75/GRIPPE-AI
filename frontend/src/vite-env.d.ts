/// <reference types="vite/client" />

interface ImportMetaEnv {
  readonly VITE_API_DATA_URL: string;
  readonly VITE_API_PREDICT_URL: string;
  readonly VITE_API_AGENT_URL: string;
  readonly VITE_API_KEY: string;
}

interface ImportMeta {
  readonly env: ImportMetaEnv;
}
