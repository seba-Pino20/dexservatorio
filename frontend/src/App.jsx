import { useCallback, useEffect, useRef, useState } from 'react'
import BirdModal from './BirdModal.jsx'
import ConfirmationEffects from './ConfirmationEffects.jsx'
import FpsCounter from './FpsCounter.jsx'
import TrackingBox from './TrackingBox.jsx'
import { prefersReducedMotion } from './ficha.js'
import { SEQUENCE_WINDOW_MS, arrivalMs, totalSequenceMs } from './secuencia.js'
import {
  createCarouselState,
  getSelectedBird,
  selectNextBird,
  startCarouselTimer,
  updateBirdList,
} from './carousel.js'
import { getDemoResponse, isDemoMode } from './demoData.js'

const POLL_INTERVAL_MS = 1000
const HOLD_ERROR_LIMIT = 5
// cada cuanto se vuelve a mirar si la ficha ya termino de escribirse, cuando el carrusel quiere rotarla
const TYPING_RETRY_MS = 100
const DEMO_MODE = isDemoMode()

function initialCarouselState() {
  if (!DEMO_MODE) {
    return createCarouselState()
  }
  return updateBirdList(createCarouselState(), getDemoResponse().aves)
}

function initialFps() {
  return DEMO_MODE ? getDemoResponse().fps_informativo : null
}

function initialRotationSeconds() {
  return DEMO_MODE ? getDemoResponse().rotation_seconds : null
}

function App() {
  const [carousel, setCarousel] = useState(initialCarouselState)
  const [rotationSeconds, setRotationSeconds] = useState(initialRotationSeconds)
  const [isOffline, setIsOffline] = useState(false)
  const [fps, setFps] = useState(initialFps)
  const [videoStreamKey, setVideoStreamKey] = useState(0)
  const [videoHidden, setVideoHidden] = useState(false)
  const refreshBirds = useRef(null)
  const carouselRef = useRef(carousel)
  const sequenceActive = useRef(false)
  const sequenceCount = useRef(0)
  const [sequence, setSequence] = useState(null)
  const typingRef = useRef(false)

  useEffect(() => {
    carouselRef.current = carousel
  }, [carousel])

  // la ficha avisa mientras se esta escribiendo, el carrusel espera a que termine para rotarla
  const handleTypingChange = useCallback((typing) => {
    typingRef.current = typing
  }, [])

  // cuando el recuadro confirma un ave, la ficha se pide de inmediato y no espera al siguiente ciclo
  // si con esa confirmacion aparece la ficha, no habia ninguna a la vista, se prepara la secuencia de destello y
  // trazo viajero, la ficha queda lista pero espera a que el trazo llegue, si la ficha ya estaba a la vista, o hay
  // otra secuencia en curso, o el sistema pide menos movimiento, no hay secuencia y todo es como antes
  const handleConfirmed = useCallback((info) => {
    if (refreshBirds.current) {
      refreshBirds.current()
    }
    const ficheVisible = carouselRef.current.selectedCode !== null
    if (!info || ficheVisible || sequenceActive.current || prefersReducedMotion()) {
      return
    }
    sequenceCount.current += 1
    sequenceActive.current = true
    setSequence({
      id: sequenceCount.current,
      trackId: info.trackId,
      rect: info.rect,
      startedAt: info.startedAt,
      arriveAt: info.startedAt + arrivalMs(),
    })
  }, [])

  // se guarda lo justo para que la ficha que aparece la use, y despues se descarta, se mide con el mismo reloj
  // que el resto de la secuencia performance.now, no con un temporizador aparte
  useEffect(() => {
    if (!sequence) {
      return undefined
    }
    const expiresAt = sequence.startedAt + Math.max(SEQUENCE_WINDOW_MS, totalSequenceMs()) + 200
    let frameId = 0

    function check() {
      if (performance.now() >= expiresAt) {
        sequenceActive.current = false
        setSequence(null)
      } else {
        frameId = requestAnimationFrame(check)
      }
    }

    frameId = requestAnimationFrame(check)
    return () => cancelAnimationFrame(frameId)
  }, [sequence])

  useEffect(() => {
    if (DEMO_MODE) {
      return undefined
    }

    let active = true
    let consecutiveErrors = 0

    async function fetchBirds() {
      try {
        const response = await fetch('/api/aves', { cache: 'no-store' })
        if (!response.ok) {
          throw new Error(`HTTP ${response.status}`)
        }
        const data = await response.json()
        if (!active) {
          return
        }

        const wasOffline = consecutiveErrors > 0
        consecutiveErrors = 0
        setIsOffline(false)
        if (wasOffline) {
          setVideoHidden(false)
          setVideoStreamKey((prev) => prev + 1)
        }
        setRotationSeconds(data.rotation_seconds)
        setFps(data.fps_informativo)
        setCarousel((prev) => updateBirdList(prev, data.aves))
      } catch {
        if (!active) {
          return
        }
        consecutiveErrors += 1
        setIsOffline(true)
        setFps(null)
        // mantiene la ultima respuesta unos segundos antes de vaciar la ficha
        if (consecutiveErrors > HOLD_ERROR_LIMIT) {
          setCarousel((prev) => updateBirdList(prev, []))
        }
      }
    }

    refreshBirds.current = fetchBirds
    fetchBirds()
    const pollId = setInterval(fetchBirds, POLL_INTERVAL_MS)
    return () => {
      active = false
      refreshBirds.current = null
      clearInterval(pollId)
    }
  }, [])

  const hasBirds = carousel.birds.length > 0

  useEffect(() => {
    if (!hasBirds || !rotationSeconds) {
      return undefined
    }
    // si toca rotar mientras la ficha se escribe, se espera a que termine y recien ahi se rota
    let retryId = 0
    function rotate() {
      if (typingRef.current) {
        retryId = setTimeout(rotate, TYPING_RETRY_MS)
      } else {
        setCarousel(selectNextBird)
      }
    }
    const stopTimer = startCarouselTimer(rotate, rotationSeconds)
    return () => {
      stopTimer()
      clearTimeout(retryId)
    }
  }, [hasBirds, rotationSeconds])

  const selectedBird = getSelectedBird(carousel)

  // dos paneles, el video a la izquierda y la ficha fija a la derecha, la ficha no tapa el video
  return (
    <main className="screen">
      <div className="video-area">
      {!videoHidden &&
        (DEMO_MODE ? (
          <video
            className="video-layer"
            src="/demo/demo.mp4"
            autoPlay
            loop
            muted
            playsInline
            onError={() => setVideoHidden(true)}
          />
        ) : (
          <img
            key={videoStreamKey}
            className="video-layer"
            src="/video"
            alt="Video del humedal"
            onError={() => setVideoHidden(true)}
          />
        ))}

      {/* en demostracion se dibujan aunque falte el video de prueba, para poder revisarlos */}
      {(!videoHidden || DEMO_MODE) && (
        <TrackingBox
          demo={DEMO_MODE}
          onConfirmed={handleConfirmed}
          sequence={sequence}
          selectedCode={selectedBird ? selectedBird.codigo_clase : null}
        />
      )}

      <FpsCounter fps={fps} />
      </div>

      <ConfirmationEffects sequence={sequence} />

      {isOffline && (
        <div className="connection-notice" role="status">
          Sin conexión con el servidor
        </div>
      )}

      <div className="side-panel">
        <BirdModal
          bird={selectedBird}
          lastBird={carousel.lastBird}
          sequence={sequence}
          onTypingChange={handleTypingChange}
        />
      </div>
    </main>
  )
}

export default App
