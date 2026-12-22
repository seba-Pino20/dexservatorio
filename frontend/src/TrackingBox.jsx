import { useEffect, useRef, useState } from 'react'
import {
  BOX_EDGE_OPACITY,
  BOX_EDGE_PX,
  BOX_GLOW_COLOR,
  BOX_GLOW_PX,
  BOX_STROKE_PX,
  BOX_UNDER_OPACITY,
  BOX_UNDER_STROKE_PX,
  applyTrackingMessage,
  boxGlowColor,
  boxFrame,
  boxRect,
  projectBox,
  pruneSmoothing,
  settleTracks,
  smoothBox,
  toWindowRect,
  visibleFrames,
} from './recuadro.js'
import { getDemoTrackingFor } from './demoData.js'
import { prefersReducedMotion } from './ficha.js'
import { flashGlow } from './secuencia.js'

const TRACKING_URL = '/api/seguimiento'
const DEMO_INTERVAL_MS = 100
const UNDER_COLOR = '#0b1215'

// tamano del area del video, la columna izquierda, el svg ocupa toda esa area
function areaSize(element) {
  const area = element && element.parentElement
  if (!area) {
    return { width: window.innerWidth, height: window.innerHeight }
  }
  return { width: area.clientWidth, height: area.clientHeight }
}

// un recuadro de esquinas redondeadas sobre el video, que sigue al ave con suavizado segun los mensajes del canal de seguimiento
// selectedCode es la especie de la ficha que se ve, con ficha abierta solo se dibujan los recuadros de esa especie
// framesRef, si llega, recibe en cada cuadro los recuadros suavizados y el svg, el desfile saca de ahi de donde sale el trazo
function TrackingBox({
  demo = false,
  onConfirmed,
  sequence = null,
  selectedCode = null,
  tracksRef: sharedTracksRef = null,
  framesRef = null,
}) {
  // las pistas se pueden compartir con la ficha, que las lee para decidir de que lado va
  const ownTracksRef = useRef({})
  const tracksRef = sharedTracksRef || ownTracksRef
  // caja suavizada de cada pista, { box, at, width, height } con el tamano de pantalla en que se calculo
  const smoothRef = useRef({})
  const confirmedCallback = useRef(onConfirmed)
  const sequenceRef = useRef(sequence)
  const svgRef = useRef(null)
  const [viewport, setViewport] = useState(() => areaSize(null))
  const [frames, setFrames] = useState([])

  useEffect(() => {
    confirmedCallback.current = onConfirmed
  }, [onConfirmed])

  useEffect(() => {
    sequenceRef.current = sequence
  }, [sequence])

  useEffect(() => {
    const onResize = () => setViewport(areaSize(svgRef.current))
    onResize()
    window.addEventListener('resize', onResize)
    return () => window.removeEventListener('resize', onResize)
  }, [])

  useEffect(() => {
    function receive(message) {
      const now = performance.now()
      const result = applyTrackingMessage(tracksRef.current, message, now)
      tracksRef.current = result.tracks
      if (result.newlyConfirmed.length > 0 && confirmedCallback.current) {
        // se avisa con el recuadro suavizado que se ve en ese momento, para dibujar el trazo hacia la ficha
        const trackId = result.newlyConfirmed[0]
        const track = result.tracks[trackId]
        const screen = areaSize(svgRef.current)
        const smoothed = smoothRef.current[trackId]
        const box = smoothed ? smoothed.box : projectBox(track.bbox, track.video, screen)
        const rect = boxRect(box, screen)
        if (rect) {
          const area = svgRef.current ? svgRef.current.getBoundingClientRect() : { left: 0, top: 0 }
          confirmedCallback.current({ trackId, rect: toWindowRect(rect, { x: area.left, y: area.top }), startedAt: now })
        }
      }
    }

    if (demo) {
      const startedAt = performance.now()
      const intervalId = setInterval(() => {
        receive(getDemoTrackingFor((performance.now() - startedAt) / 1000))
      }, DEMO_INTERVAL_MS)
      return () => clearInterval(intervalId)
    }

    // EventSource se reconecta solo si el servidor se cae
    const source = new EventSource(TRACKING_URL)
    source.onmessage = (event) => {
      try {
        receive(JSON.parse(event.data))
      } catch {
        // un mensaje danado se ignora y se espera el siguiente
      }
    }
    return () => source.close()
  }, [demo, tracksRef])

  useEffect(() => {
    let frameId = 0
    let wasEmpty = true

    function loop() {
      const now = performance.now()
      tracksRef.current = settleTracks(tracksRef.current, now)
      // se olvida el suavizado de las pistas que ya no existen
      smoothRef.current = pruneSmoothing(smoothRef.current, tracksRef.current)
      const screen = areaSize(svgRef.current)
      const current = sequenceRef.current
      const smooth = !prefersReducedMotion()
      const next = Object.values(tracksRef.current)
        .map((track) => {
          const target = projectBox(track.bbox, track.video, screen)
          const previous = smoothRef.current[track.id]
          // sin suavizado, o si cambio el tamano de la pantalla, la caja salta directo a su lugar
          const usable = smooth && previous && previous.width === screen.width && previous.height === screen.height
          const box = smoothBox(usable ? previous.box : null, target, usable ? now - previous.at : 0)
          smoothRef.current[track.id] = { box, at: now, width: screen.width, height: screen.height }
          const frame = boxFrame(track, box, screen, now)
          // el borde del ave que confirma brilla un poco mientras dura el destello
          if (frame && current && current.trackId === track.id) {
            frame.glowPx = flashGlow(now - current.startedAt)
          }
          return frame
        })
        .filter(Boolean)
      if (framesRef) {
        framesRef.current = { frames: next, svg: svgRef.current }
      }
      // solo se vuelve a dibujar si hay recuadros, o una ultima vez para borrar los que quedaron
      if (next.length > 0 || !wasEmpty) {
        setFrames(next)
      }
      wasEmpty = next.length === 0
      frameId = requestAnimationFrame(loop)
    }

    frameId = requestAnimationFrame(loop)
    return () => cancelAnimationFrame(frameId)
  }, [tracksRef, framesRef])

  const baseGlow = `drop-shadow(0 0 ${BOX_GLOW_PX}px ${BOX_GLOW_COLOR})`

  return (
    <svg
      ref={svgRef}
      className="box-layer"
      width={viewport.width}
      height={viewport.height}
      viewBox={`0 0 ${viewport.width} ${viewport.height}`}
      aria-hidden="true"
      focusable="false"
    >
      {/* se filtra en el mismo render que cambia la ficha, asi el recuadro cambia junto con ella */}
      {visibleFrames(frames, selectedCode).map((frame) => {
        const { rect } = frame
        const shape = {
          x: rect.x,
          y: rect.y,
          width: rect.width,
          height: rect.height,
          rx: rect.radius,
          ry: rect.radius,
          fill: 'none',
          strokeLinejoin: 'round',
        }
        const glow = frame.glowPx > 0 ? ` drop-shadow(0 0 ${frame.glowPx.toFixed(1)}px ${boxGlowColor(0.95)})` : ''
        return (
          <g
            key={frame.id}
            opacity={frame.opacity}
            data-box={frame.id}
            data-cx={(rect.x + rect.width / 2).toFixed(1)}
            data-cy={(rect.y + rect.height / 2).toFixed(1)}
          >
            <rect {...shape} stroke={UNDER_COLOR} strokeWidth={BOX_UNDER_STROKE_PX} strokeOpacity={BOX_UNDER_OPACITY} />
            <rect
              {...shape}
              stroke={UNDER_COLOR}
              strokeWidth={BOX_STROKE_PX + 2 * BOX_EDGE_PX}
              strokeOpacity={BOX_EDGE_OPACITY}
            />
            <rect {...shape} stroke={frame.color} strokeWidth={BOX_STROKE_PX} style={{ filter: baseGlow + glow }} />
          </g>
        )
      })}
    </svg>
  )
}

export default TrackingBox
