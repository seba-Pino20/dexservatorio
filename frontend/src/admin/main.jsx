// punto de entrada del panel de administracion, aparte de la interfaz del totem, que no lo enlaza
import { StrictMode } from 'react'
import { createRoot } from 'react-dom/client'
import './admin.css'
import Admin from './Admin.jsx'

createRoot(document.getElementById('root')).render(
  <StrictMode>
    <Admin />
  </StrictMode>,
)
