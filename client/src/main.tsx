import { StrictMode } from 'react'
import { createRoot } from 'react-dom/client'
import './index.css'
import App from './App.tsx'
import { applyLang } from './i18n'
import { applyTheme, initialTheme } from './lib/theme'

// Theme the page before it is drawn, so a driver who chose the dark theme never sees a white flash.
applyTheme(initialTheme())
applyLang()

createRoot(document.getElementById('root')!).render(
  <StrictMode>
    <App />
  </StrictMode>,
)
