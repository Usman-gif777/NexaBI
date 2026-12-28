import { StrictMode } from 'react'
import { createRoot } from 'react-dom/client'
import '@/lib/history-guard' // must be registered before React Router's popstate listener
import { App } from '@/app'
import '@/index.css'

createRoot(document.getElementById('root')!).render(
  <StrictMode>
    <App />
  </StrictMode>,
)
