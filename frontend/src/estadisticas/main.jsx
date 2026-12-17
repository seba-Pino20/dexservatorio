// punto de entrada de la pagina de estadisticas, aparte de la interfaz del totem, que no la enlaza
import { StrictMode } from 'react'
import { createRoot } from 'react-dom/client'
import './estadisticas.css'
import Estadisticas from './Estadisticas.jsx'

createRoot(document.getElementById('root')).render(
  <StrictMode>
    <Estadisticas />
  </StrictMode>,
)
