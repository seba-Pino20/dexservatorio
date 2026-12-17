import { useEffect, useState } from 'react'
import { formatFps, initialFpsVisible, isFpsToggleKey } from './fps.js'

// texto chico arriba a la derecha del video, por debajo de los recuadros y sin recibir clics
function FpsCounter({ fps }) {
  const [visible, setVisible] = useState(() => initialFpsVisible(window.location.search))

  useEffect(() => {
    function onKeyDown(event) {
      if (isFpsToggleKey(event)) {
        setVisible((prev) => !prev)
      }
    }
    window.addEventListener('keydown', onKeyDown)
    return () => window.removeEventListener('keydown', onKeyDown)
  }, [])

  if (!visible) {
    return null
  }
  return (
    <div className="fps-counter" aria-hidden="true">
      {formatFps(fps)}
    </div>
  )
}

export default FpsCounter
