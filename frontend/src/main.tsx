import { StrictMode } from 'react'
import { createRoot } from 'react-dom/client'
import './index.css'
import App from './App.tsx'

// Point d'entrée de l'application : monte le composant racine <App /> dans
// l'élément #root du index.html. StrictMode active des vérifications
// supplémentaires de React en développement (détecte les effets de bord
// non idempotents), sans effet en production.
createRoot(document.getElementById('root')!).render(
  <StrictMode>
    <App />
  </StrictMode>,
)
