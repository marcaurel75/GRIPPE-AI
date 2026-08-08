import { defineConfig } from 'vitest/config'
import react from '@vitejs/plugin-react'

// https://vite.dev/config/
export default defineConfig({
  plugins: [react()],
  test: {
    environment: 'jsdom',
    setupFiles: ['./src/test/setup.ts'],
    globals: true,
    // Le pool "forks" par défaut échoue à démarrer ses workers dans cet
    // environnement de développement sandboxé (timeout) — "threads"
    // fonctionne de façon fiable ici sans changer le comportement des tests.
    pool: 'threads',
  },
})
