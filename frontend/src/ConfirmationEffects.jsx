import { useEffect, useState } from 'react'
import { BOX_COLOR, boxGlowColor, rectCenter, rectEdgePoint } from './recuadro.js'
import {
  anchorPoint,
  arrivalFlash,
  buildCurve,
  cometSegments,
  flashRect,
  sequencePhase,
} from './secuencia.js'

const PORTRAIT_QUERY = '(max-width: 700px) and (orientation: portrait)'
const GLOW_COLOR = BOX_COLOR
const GLOW_FILTER = `drop-shadow(0 0 6px ${boxGlowColor(0.9)})`
const HEAD_COLOR = '#fffbe0'

// medidas de la ficha en la ventana, va dentro del panel lateral fijo y su entrada no usa transform
function readPanel() {
  const element = document.querySelector('.bird-panel')
  if (!element) {
    return null
  }
  const box = element.getBoundingClientRect()
  return { left: box.left, top: box.top, width: box.width, height: box.height }
}

function computeFrame(sequence, elapsed) {
  const phase = sequencePhase(elapsed)
  const width = window.innerWidth
  const height = window.innerHeight
  const portrait = window.matchMedia(PORTRAIT_QUERY).matches
  const panel = readPanel() || { left: width * 0.6, top: 0, width: width * 0.4, height }
  // el trazo sale del borde del recuadro suavizado que se veia al confirmarse, en la recta hacia el punto de la ficha
  // la ficha esta en el lado contrario del ave, el trazo llega al borde que mira hacia el ave
  const side = panel.left + panel.width / 2 < width / 2 ? 'left' : 'right'
  const anchor = anchorPoint(panel, rectCenter(sequence.rect), portrait, side)
  const start = rectEdgePoint(sequence.rect, sequence.rect.radius, anchor)
  const curve = buildCurve(start, anchor)
  return {
    width,
    height,
    anchor,
    flash: phase.flash === null ? null : flashRect(phase.flash, sequence.rect),
    comet: phase.travel === null ? null : cometSegments(curve, phase.travel),
    arrival: phase.arrival === null ? null : { center: anchor, ...arrivalFlash(phase.arrival) },
    done: phase.done,
  }
}

// destello al confirmarse el ave, trazo viajero hasta la ficha y destello de llegada, solo dibuja, la ficha espera
// a que el trazo llegue por su cuenta, ver BirdModal
function ConfirmationEffects({ sequence }) {
  const [frame, setFrame] = useState(null)

  useEffect(() => {
    if (!sequence) {
      return undefined
    }
    let frameId = 0

    // el ciclo sigue mientras exista la secuencia, app la descarta al vencer, y solo dibuja mientras no termina
    function loop() {
      const next = computeFrame(sequence, performance.now() - sequence.startedAt)
      setFrame(next.done ? null : next)
      frameId = requestAnimationFrame(loop)
    }

    frameId = requestAnimationFrame(loop)
    return () => {
      cancelAnimationFrame(frameId)
      setFrame(null)
    }
  }, [sequence])

  if (!sequence || !frame) {
    return null
  }

  return (
    <svg
      className="sequence-layer"
      width={frame.width}
      height={frame.height}
      viewBox={`0 0 ${frame.width} ${frame.height}`}
      aria-hidden="true"
      focusable="false"
      data-inicio={sequence.startedAt}
    >
      <g className="sequence-glow" style={{ filter: GLOW_FILTER }}>
        {frame.flash && (
          <rect
            x={frame.flash.x}
            y={frame.flash.y}
            width={frame.flash.width}
            height={frame.flash.height}
            rx={frame.flash.radius}
            ry={frame.flash.radius}
            fill="none"
            stroke={GLOW_COLOR}
            strokeWidth={frame.flash.strokeWidth}
            strokeLinejoin="round"
            opacity={frame.flash.opacity}
          />
        )}
        {frame.comet && (
          <g strokeLinecap="round">
            {frame.comet.segments.map((segment, index) => (
              <line
                key={index}
                x1={segment.from.x}
                y1={segment.from.y}
                x2={segment.to.x}
                y2={segment.to.y}
                stroke={index === frame.comet.segments.length - 1 ? HEAD_COLOR : GLOW_COLOR}
                strokeWidth={segment.width}
                opacity={segment.opacity}
              />
            ))}
            <circle cx={frame.comet.head.x} cy={frame.comet.head.y} r="4.5" fill={HEAD_COLOR} />
          </g>
        )}
        {frame.arrival && (
          <circle
            cx={frame.arrival.center.x}
            cy={frame.arrival.center.y}
            r={frame.arrival.radius}
            fill={GLOW_COLOR}
            fillOpacity={0.45 * frame.arrival.opacity}
            stroke={HEAD_COLOR}
            strokeWidth="2"
            opacity={frame.arrival.opacity}
          />
        )}
      </g>
    </svg>
  )
}

export default ConfirmationEffects
