import { useCallback, useEffect, useRef, useState } from 'react'
import BirdModal from './BirdModal.jsx'
import ConfirmationEffects from './ConfirmationEffects.jsx'
import FpsCounter from './FpsCounter.jsx'
import ParadeIndicator from './ParadeIndicator.jsx'
import TrackingBox from './TrackingBox.jsx'
import { prefersReducedMotion } from './ficha.js'
import { toWindowRect } from './recuadro.js'
import { SEQUENCE_WINDOW_MS, arrivalMs, totalSequenceMs } from './secuencia.js'
import {
  createCarouselState,
  getSelectedBird,
  selectNextBird,
  startCarouselTimer,
  updateBirdList,
} from './carousel.js'
import {
  PARADE_TICK_MS,
  createParadeState,
  isParadeActive,
  nextParadeBird,
  paradeDwellMs,
  paradeProgress,
  pickParadeFrame,
  updateParadeBirds,
} from './desfile.js'
import { watchCursor } from './cursor.js'
import { getDemoResponse, isDemoMode } from './demoData.js'
import {
  PANEL_CHECK_MS,
  canStartRequest,
  checkOffline,
  createConnectionState,
  fetchWithTimeout,
  panelBlankTooLong,
  panelIsShowing,
  requestFailed,
  requestStarted,
  requestSucceeded,
  watchPanel,
} from './conexion.js'

const POLL_INTERVAL_MS = 1000
// cada cuanto se vuelve a mirar si la ficha ya termino de escribirse, cuando el carrusel quiere rotarla
const TYPING_RETRY_MS = 100
const DEMO_MODE = isDemoMode()

function initialCarouselState() {
  if (!DEMO_MODE) {
    return createCarouselState()
  }
  return updateBirdList(createCarouselState(), getDemoResponse().aves)
}

function initialParadeState() {
  if (!DEMO_MODE) {
    return createParadeState()
  }
  return updateParadeBirds(createParadeState(), getDemoResponse().aves, 0)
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
  // modo desfile, con 2 o mas aves la ficha la elige desfile.js y no el carrusel
  const [parade, setParade] = useState(initialParadeState)
  const paradeRef = useRef(parade)
  // recuadros suavizados que deja TrackingBox en cada cuadro, de ahi sale el trazo de cada ave del desfile
  const framesRef = useRef(null)
  // vigilancia del panel, si queda sin ficha ni mensaje demasiado tiempo, se vuelve a armar con el mensaje sin aves
  const sidePanelRef = useRef(null)
  const [panelKey, setPanelKey] = useState(0)

  // el cursor se ve mientras se mueve el mouse y se oculta solo tras 3 s quieto
  useEffect(() => watchCursor(document.documentElement), [])

  useEffect(() => {
    carouselRef.current = carousel
  }, [carousel])

  useEffect(() => {
    paradeRef.current = parade
  }, [parade])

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
    let connection = createConnectionState(performance.now())

    // sin una respuesta buena en el tiempo limite, aviso de sin conexion y el panel queda sin aves
    function applyOffline(now) {
      const next = checkOffline(connection, now)
      if (next === connection) {
        return
      }
      connection = next
      setIsOffline(connection.offline)
      if (connection.offline) {
        setFps(null)
        setCarousel((prev) => updateBirdList(prev, []))
        setParade((prev) => updateParadeBirds(prev, [], now))
      }
    }

    async function fetchBirds() {
      if (!canStartRequest(connection)) {
        return
      }
      connection = requestStarted(connection)
      try {
        const data = await fetchWithTimeout('/api/aves')
        if (!active) {
          return
        }
        const receivedAt = performance.now()
        connection = requestSucceeded(connection, receivedAt)
        setIsOffline(false)
        // al volver la conexion se abren de nuevo el video y el seguimiento, que pudieron quedar colgados
        if (connection.recovered) {
          setVideoHidden(false)
          setVideoStreamKey((prev) => prev + 1)
        }
        setRotationSeconds(data.rotation_seconds)
        setFps(data.fps_informativo)
        setCarousel((prev) => updateBirdList(prev, data.aves))
        setParade((prev) => updateParadeBirds(prev, data.aves, receivedAt))
      } catch {
        if (!active) {
          return
        }
        connection = requestFailed(connection)
        applyOffline(performance.now())
      }
    }

    refreshBirds.current = fetchBirds
    fetchBirds()
    const pollId = setInterval(() => {
      applyOffline(performance.now())
      fetchBirds()
    }, POLL_INTERVAL_MS)
    return () => {
      active = false
      refreshBirds.current = null
      clearInterval(pollId)
    }
  }, [])

  // ninguna situacion normal deja el panel vacio mas de un segundo, si pasa el limite se vacia la lista y el panel se
  // vuelve a montar, asi el mensaje sin aves aparece de inmediato, la siguiente respuesta trae de nuevo las aves
  useEffect(() => {
    let blankSince = null
    const checkId = setInterval(() => {
      const now = performance.now()
      blankSince = watchPanel(blankSince, panelIsShowing(sidePanelRef.current), now)
      if (!panelBlankTooLong(blankSince, now)) {
        return
      }
      blankSince = null
      if (!DEMO_MODE) {
        setCarousel((prev) => updateBirdList(prev, []))
        setParade((prev) => updateParadeBirds(prev, [], now))
      }
      setPanelKey((prev) => prev + 1)
    }, PANEL_CHECK_MS)
    return () => clearInterval(checkId)
  }, [])

  const hasBirds = carousel.birds.length > 0
  const paradeActive = isParadeActive(parade)

  // en el desfile, cuando entra la siguiente ave, sale el trazo desde su recuadro hasta la ficha, como al confirmarse
  // se arma en el mismo momento en que cambia la ficha, asi la ficha nueva lo ve y espera su llegada, sin recuadro
  // de esa especie, con otra secuencia en curso o con menos movimiento, la ficha entra sin trazo
  const startParadeSequence = useCallback((code, now) => {
    const shared = framesRef.current
    if (!shared || !shared.svg || sequenceActive.current || prefersReducedMotion()) {
      return
    }
    const frame = pickParadeFrame(shared.frames, code)
    if (!frame) {
      return
    }
    const area = shared.svg.getBoundingClientRect()
    sequenceCount.current += 1
    sequenceActive.current = true
    setSequence({
      id: sequenceCount.current,
      trackId: frame.id,
      rect: toWindowRect(frame.rect, { x: area.left, y: area.top }),
      startedAt: now,
      arriveAt: now + arrivalMs(),
      parade: true,
      code,
    })
  }, [])

  // reloj del desfile, mira seguido si la ficha cumplio su tiempo, el estado se calcula aparte con desfile.js
  useEffect(() => {
    if (!paradeActive) {
      return undefined
    }
    const minMs = paradeDwellMs()
    const tickId = setInterval(() => {
      const now = performance.now()
      const options = { minMs, typing: typingRef.current }
      const previous = paradeRef.current
      const next = nextParadeBird(previous, now, options)
      if (next === previous) {
        return
      }
      // se adelanta la referencia para que el siguiente tick no repita el cambio antes de que react dibuje
      paradeRef.current = next
      if (next.entries !== previous.entries) {
        startParadeSequence(next.currentCode, now)
      }
      setParade((prev) => nextParadeBird(prev, now, options))
    }, PARADE_TICK_MS)
    return () => clearInterval(tickId)
  }, [paradeActive, startParadeSequence])

  useEffect(() => {
    if (!hasBirds || !rotationSeconds || paradeActive) {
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
  }, [hasBirds, rotationSeconds, paradeActive])

  // con 0 o 1 ave manda el carrusel, como siempre, con 2 o mas el desfile
  const selectedBird = paradeActive ? parade.current : getSelectedBird(carousel)
  const paradeLeaving = paradeActive && parade.leavingAt !== null

  // la ultima ficha que se vio, para que al irse se desvanezca con sus propios datos
  const [lastShown, setLastShown] = useState(null)
  if (selectedBird && selectedBird !== lastShown) {
    setLastShown(selectedBird)
  }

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
          key={videoStreamKey}
          demo={DEMO_MODE}
          onConfirmed={handleConfirmed}
          sequence={sequence}
          selectedCode={selectedBird ? selectedBird.codigo_clase : null}
          framesRef={framesRef}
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

      <div ref={sidePanelRef} className={`side-panel${paradeActive ? ' has-parade' : ''}`}>
        <BirdModal
          key={panelKey}
          bird={selectedBird}
          lastBird={lastShown}
          sequence={sequence}
          onTypingChange={handleTypingChange}
          parade={paradeActive}
          leaving={paradeLeaving}
        />
        <ParadeIndicator {...(paradeActive ? paradeProgress(parade) : { index: 0, total: 0 })} />
      </div>
    </main>
  )
}

export default App
