// secuencia que se muestra cuando una pista se confirma y con eso aparece la ficha
// 1. destello, un rectangulo redondeado que se expande y se desvanece, y un brillo leve en el borde del recuadro
// 2. trazo viajero, un segmento corto y luminoso, como un cometa, que va del borde del recuadro al borde de la ficha
// 3. al llegar, un pequeno destello y recien ahi empieza la animacion de entrada de la ficha
// aqui esta la parte pura, curva y tiempos, sin react, para poder probarla con vitest
import { cornerRadius, rectCenter } from './recuadro.js'
import { TIME_SCALE } from './tiempo.js'

// ----------------------------------------------------------------------------------------------------------
// ajustes de la secuencia, tiempos en milisegundos a velocidad normal
export const FLASH_MS = 300 // duracion del destello
export const TRAVEL_START_MS = 20 // cuando sale el trazo, contado desde la confirmacion
export const TRAVEL_MS = 450 // duracion del viaje del trazo
export const ARRIVAL_FLASH_MS = 220 // destello pequeno en el punto de llegada
export const COMET_LENGTH_FRACTION = 0.08 // largo del segmento luminoso, fraccion del largo de la curva
export const CURVE_BEND = 0.22 // curvatura, 0 es una recta, 0,3 ya es una curva marcada
export const CURVE_REACH = 0.3 // donde quedan los puntos de control a lo largo de la curva, 0 a 0,5
export const FLASH_EXPAND = 0.22 // cuanto crece el rectangulo del destello, 0,22 = 22% mas grande
export const FLASH_GLOW_PX = 8 // brillo que se suma al borde del recuadro durante el destello
export const ANCHOR_MARGIN_PX = 24 // cuanto se aleja el punto de llegada de las esquinas de la ficha
// ----------------------------------------------------------------------------------------------------------

// tiempo maximo que puede retrasarse la ficha por culpa de la secuencia, a velocidad normal
export const MAX_FICHA_DELAY_MS = 500
// la confirmacion se guarda este tiempo para que la ficha que aparece la use, y despues se descarta
export const SEQUENCE_WINDOW_MS = 1500

const CURVE_SAMPLES = 48
const COMET_SEGMENTS = 14

function clamp(value, min, max) {
  return Math.min(Math.max(value, min), max)
}

// aceleracion suave, arranca y frena despacio
export function easeInOut(p) {
  const t = clamp(p, 0, 1)
  return t < 0.5 ? 4 * t * t * t : 1 - (-2 * t + 2) ** 3 / 2
}

function easeOut(p) {
  return 1 - (1 - clamp(p, 0, 1)) ** 3
}

// --- tiempos ---

// cuando llega el trazo a la ficha, desde ese momento empieza la entrada de la ficha
export function arrivalMs(scale = TIME_SCALE) {
  return (TRAVEL_START_MS + TRAVEL_MS) * scale
}

// cuanto dura todo, incluido el destello de llegada
export function totalSequenceMs(scale = TIME_SCALE) {
  return Math.max(FLASH_MS * scale, arrivalMs(scale) + ARRIVAL_FLASH_MS * scale)
}

// en que fase va la secuencia a los elapsedMs de la confirmacion, cada fase da su avance de 0 a 1, o null si no esta activa
export function sequencePhase(elapsedMs, scale = TIME_SCALE) {
  const flash = elapsedMs >= 0 && elapsedMs < FLASH_MS * scale ? elapsedMs / (FLASH_MS * scale) : null
  const travelRaw = (elapsedMs - TRAVEL_START_MS * scale) / (TRAVEL_MS * scale)
  const traveling = travelRaw >= 0 && travelRaw < 1
  const sinceArrival = elapsedMs - arrivalMs(scale)
  const arriving = sinceArrival >= 0 && sinceArrival < ARRIVAL_FLASH_MS * scale
  return {
    flash,
    travel: traveling ? easeInOut(travelRaw) : null,
    arrival: arriving ? sinceArrival / (ARRIVAL_FLASH_MS * scale) : null,
    arrived: elapsedMs >= arrivalMs(scale),
    done: elapsedMs >= totalSequenceMs(scale),
  }
}

// brillo extra del borde del recuadro mientras dura el destello, sube y baja una vez
export function flashGlow(elapsedMs, scale = TIME_SCALE) {
  const p = elapsedMs / (FLASH_MS * scale)
  return p >= 0 && p <= 1 ? FLASH_GLOW_PX * Math.sin(Math.PI * p) : 0
}

// rectangulo del destello, crece desde su centro y se desvanece, las esquinas siguen la regla del recuadro
export function flashRect(progress, rect) {
  const e = easeOut(progress)
  const grow = 1 + FLASH_EXPAND * e
  const width = rect.width * grow
  const height = rect.height * grow
  const center = rectCenter(rect)
  return {
    x: center.x - width / 2,
    y: center.y - height / 2,
    width,
    height,
    radius: cornerRadius(width, height),
    opacity: 0.85 * (1 - progress),
    strokeWidth: 1 + 4 * (1 - progress),
  }
}

// --- geometria ---

// punto de la ficha al que llega el trazo, en pantallas anchas el borde que mira al ave, el izquierdo si la ficha
// esta a la derecha y el derecho si esta a la izquierda, y en telefono vertical el borde superior
// el punto se desliza por ese borde hasta quedar a la altura del recuadro, sin pasar de las esquinas
export function anchorPoint(panel, boxCenter, portrait, side = 'right') {
  if (portrait) {
    const min = panel.left + ANCHOR_MARGIN_PX
    const max = panel.left + panel.width - ANCHOR_MARGIN_PX
    return { x: clamp(boxCenter.x, min, Math.max(min, max)), y: panel.top }
  }
  const min = panel.top + ANCHOR_MARGIN_PX
  const max = panel.top + panel.height - ANCHOR_MARGIN_PX
  return { x: side === 'left' ? panel.left + panel.width : panel.left, y: clamp(boxCenter.y, min, Math.max(min, max)) }
}

export function bezierPoint(p0, p1, p2, p3, t) {
  const u = 1 - t
  const a = u * u * u
  const b = 3 * u * u * t
  const c = 3 * u * t * t
  const d = t * t * t
  return { x: a * p0.x + b * p1.x + c * p2.x + d * p3.x, y: a * p0.y + b * p1.y + c * p2.y + d * p3.y }
}

// curva de bezier suave de p0 a p3. los puntos de control se alejan de la recta hacia un mismo lado, hacia arriba
// o, si va en vertical, hacia la derecha, con CURVE_BEND de su largo, guarda una tabla de largos para poder
// moverse por fracciones del largo real de la curva y no por el parametro t, que no es uniforme
export function buildCurve(p0, p3, bend = CURVE_BEND, reach = CURVE_REACH) {
  const dx = p3.x - p0.x
  const dy = p3.y - p0.y
  const distance = Math.hypot(dx, dy) || 1
  const ux = dx / distance
  const uy = dy / distance
  let nx = -uy
  let ny = ux
  if (ny > 0 || (ny === 0 && nx < 0)) {
    nx = -nx
    ny = -ny
  }
  const offset = distance * bend
  const p1 = { x: p0.x + dx * reach + nx * offset, y: p0.y + dy * reach + ny * offset }
  const p2 = { x: p3.x - dx * reach + nx * offset, y: p3.y - dy * reach + ny * offset }
  const table = [0]
  let previous = p0
  let total = 0
  for (let i = 1; i <= CURVE_SAMPLES; i += 1) {
    const point = bezierPoint(p0, p1, p2, p3, i / CURVE_SAMPLES)
    total += Math.hypot(point.x - previous.x, point.y - previous.y)
    table.push(total)
    previous = point
  }
  return { p0, p1, p2, p3, length: total, table }
}

// punto de la curva a una fraccion s, de 0 a 1, de su largo
export function pointAtFraction(curve, fraction) {
  const target = clamp(fraction, 0, 1) * curve.length
  let low = 0
  let high = CURVE_SAMPLES
  while (low < high - 1) {
    const middle = (low + high) >> 1
    if (curve.table[middle] <= target) {
      low = middle
    } else {
      high = middle
    }
  }
  const span = curve.table[high] - curve.table[low]
  const part = span > 0 ? (target - curve.table[low]) / span : 0
  return bezierPoint(curve.p0, curve.p1, curve.p2, curve.p3, (low + part) / CURVE_SAMPLES)
}

// el segmento viajero, del punto, head - 8% del largo, hasta head, cada trozo trae su opacidad y su grosor
// la cola es transparente y fina, y la cabeza brillante y mas gruesa
export function cometSegments(curve, head) {
  const tail = Math.max(0, head - COMET_LENGTH_FRACTION)
  const segments = []
  for (let i = 0; i < COMET_SEGMENTS; i += 1) {
    const from = tail + ((head - tail) * i) / COMET_SEGMENTS
    const to = tail + ((head - tail) * (i + 1)) / COMET_SEGMENTS
    const level = (i + 1) / COMET_SEGMENTS
    segments.push({
      from: pointAtFraction(curve, from),
      to: pointAtFraction(curve, to),
      opacity: level * level,
      width: 1.5 + 4.5 * level,
    })
  }
  return { head: pointAtFraction(curve, head), segments }
}

// destello pequeno en el punto de llegada
export function arrivalFlash(progress) {
  const e = easeOut(progress)
  return { radius: 4 + 24 * e, opacity: 0.9 * (1 - progress) }
}
