// logica pura del recuadro de seguimiento, sin react, para poder probarla con vitest
// un rectangulo de esquinas redondeadas rodea al ave y la sigue con suavizado, todo en pixeles de la pantalla
import { TIME_SCALE } from './tiempo.js'

// ---------------------------------------------------------------------------------------------------------
// ajustes del recuadro, para cambiar como se ve se tocan solo estos valores y se recompila con npm run build
// dentro de frontend, los tamanos estan en pixeles de la pantalla
// margen entre el ave y el recuadro, este porcentaje del lado mayor del recuadro del ave, con un minimo en pixeles
export const BOX_MARGIN_RATIO = 0.06
export const BOX_MARGIN_MIN_PX = 8
// radio de las esquinas, este porcentaje del lado menor, entre el minimo y el maximo, y nunca mas de la mitad del lado menor
export const BOX_RADIUS_RATIO = 0.2
export const BOX_RADIUS_MIN_PX = 10
export const BOX_RADIUS_MAX_PX = 30
// trazo fino, y un contorno oscuro mas grueso debajo para que se lea sobre cualquier fondo
export const BOX_STROKE_PX = 3
export const BOX_UNDER_STROKE_PX = 7
export const BOX_UNDER_OPACITY = 0.4
// borde oscuro muy fino pegado a cada lado del trazo, el turquesa se pierde sobre cielos claros sin el
export const BOX_EDGE_PX = 1
export const BOX_EDGE_OPACITY = 0.85
// brillo suave en el borde drop-shadow y su color, blanco translucido
export const BOX_GLOW_PX = 4
export const BOX_GLOW_COLOR = 'rgba(255, 255, 255, 0.6)'
// suavizado al seguir al ave, constante de tiempo de la interpolacion exponencial, y tiempo maximo entre cuadros que se
// usa en el calculo, si un cuadro tarda mas, no da un salto brusco
export const SMOOTHING_MS = 90
export const MAX_FRAME_DT_MS = 100
// el recuadro nunca toca el borde de la pantalla, queda a esta distancia para que el trazo y el brillo se vean completos
export const SCREEN_EDGE_INSET_PX = 4
// ---------------------------------------------------------------------------------------------------------

// tiempos del recuadro, milisegundos o segundos, a velocidad normal
export const CLOSE_MS = 250 // de blanco a turquesa al confirmar
export const FADE_MS = 300 // se desvanece cuando el ave se va
// el recuadro aparece cuando la pista lleva este tiempo de vida, con un fundido de entrada corto, asi no
// se dibuja sobre detecciones sueltas que desaparecen enseguida
export const BOX_DELAY_SECONDS = 0.4
export const FADE_IN_MS = 150
export const STALE_MS = 1500

// color del recuadro confirmado, de su destello y del trazo hasta la ficha, en un solo lugar
// es el turquesa de marca del parque, el mismo --accent de index.css, una prueba revisa que coincidan
export const BOX_COLOR = '#00b6dd'
export const ANALYZING_COLOR = [255, 255, 255]
export const CONFIRMED_COLOR = [1, 3, 5].map((start) => parseInt(BOX_COLOR.slice(start, start + 2), 16))

// brillo del color del recuadro con la transparencia pedida, para los drop-shadow
export function boxGlowColor(alpha) {
  return `rgba(${CONFIRMED_COLOR.join(', ')}, ${alpha})`
}

function clamp(value, min, max) {
  return Math.min(Math.max(value, min), max)
}

export function closeProgress(confirmedAt, now, scale = TIME_SCALE) {
  if (confirmedAt === null || confirmedAt === undefined) {
    return 0
  }
  return clamp((now - confirmedAt) / (CLOSE_MS * scale), 0, 1)
}

// como se ve el video con object-fit, contain dentro de su columna, se escala hasta que cabe completo y sobran
// franjas arriba y abajo o a los lados, antes era cover y en una columna angosta recortaba las aves de los bordes
export function containTransform(video, viewport) {
  const scale = Math.min(viewport.width / video.ancho, viewport.height / video.alto)
  return {
    scale,
    offsetX: (viewport.width - video.ancho * scale) / 2,
    offsetY: (viewport.height - video.alto * scale) / 2,
  }
}

// el recuadro del ave, en pixeles del cuadro, llevado a pixeles de pantalla
export function projectBox(bbox, video, viewport) {
  const { scale, offsetX, offsetY } = containTransform(video, viewport)
  const [x1, y1, x2, y2] = bbox
  return {
    cx: ((x1 + x2) / 2) * scale + offsetX,
    cy: ((y1 + y2) / 2) * scale + offsetY,
    width: (x2 - x1) * scale,
    height: (y2 - y1) * scale,
  }
}

// --- suavizado ---

// interpolacion exponencial hacia el objetivo, en cada cuadro recorre la fraccion 1 - e^(-dt/constante) de lo que falta
// sin estado anterior, la primera vez, o sin suavizado, aparece directo en su lugar
export function smoothBox(previous, target, dtMs, smoothingMs = SMOOTHING_MS) {
  if (!previous) {
    return { ...target }
  }
  const dt = clamp(dtMs, 0, MAX_FRAME_DT_MS)
  const alpha = 1 - Math.exp(-dt / smoothingMs)
  return {
    cx: previous.cx + (target.cx - previous.cx) * alpha,
    cy: previous.cy + (target.cy - previous.cy) * alpha,
    width: previous.width + (target.width - previous.width) * alpha,
    height: previous.height + (target.height - previous.height) * alpha,
  }
}

// deja solo el estado de las pistas que siguen existiendo, devuelve un objeto nuevo
export function pruneSmoothing(state, tracks) {
  const next = {}
  for (const id of Object.keys(state)) {
    if (Object.prototype.hasOwnProperty.call(tracks, id)) {
      next[id] = state[id]
    }
  }
  return next
}

// --- geometria del rectangulo ---

// el recuadro del ave con su margen, un porcentaje del lado mayor, con minimo en pixeles, igual en los 4 lados
export function paddedRect(box) {
  const margin = Math.max(BOX_MARGIN_MIN_PX, BOX_MARGIN_RATIO * Math.max(box.width, box.height))
  const width = box.width + 2 * margin
  const height = box.height + 2 * margin
  return { x: box.cx - width / 2, y: box.cy - height / 2, width, height }
}

// radio de las esquinas, el porcentaje del lado menor entre el minimo y el maximo, sin pasar de la mitad del lado menor
export function cornerRadius(width, height) {
  const side = Math.min(width, height)
  const radius = clamp(BOX_RADIUS_RATIO * side, BOX_RADIUS_MIN_PX, BOX_RADIUS_MAX_PX)
  return Math.max(0, Math.min(radius, side / 2))
}

// mete el rectangulo dentro de la pantalla, con un pequeno margen, para que un ave pegada al borde no deje el trazo cortado
// devuelve null si el ave quedo fuera de la pantalla y no hay nada que dibujar
export function fitRect(rect, viewport, inset = SCREEN_EDGE_INSET_PX) {
  const x1 = clamp(rect.x, inset, viewport.width - inset)
  const y1 = clamp(rect.y, inset, viewport.height - inset)
  const x2 = clamp(rect.x + rect.width, inset, viewport.width - inset)
  const y2 = clamp(rect.y + rect.height, inset, viewport.height - inset)
  const width = x2 - x1
  const height = y2 - y1
  if (width < 1 || height < 1) {
    return null
  }
  return { x: x1, y: y1, width, height }
}

// el rectangulo que se dibuja para una caja ya proyectada y suavizada
export function boxRect(box, viewport) {
  const rect = fitRect(paddedRect(box), viewport)
  if (!rect) {
    return null
  }
  return { ...rect, radius: cornerRadius(rect.width, rect.height) }
}

// un rectangulo del area del video llevado a la ventana, el area ya no empieza en la esquina porque tiene margen y borde
// el trazo hacia la ficha y su destello se dibujan en coordenadas de la ventana
export function toWindowRect(rect, origin) {
  return { ...rect, x: rect.x + origin.x, y: rect.y + origin.y }
}

export function rectCenter(rect) {
  return { x: rect.x + rect.width / 2, y: rect.y + rect.height / 2 }
}

// distancia con signo de un punto al rectangulo redondeado, negativa dentro, cero en el borde y positiva fuera
export function roundedRectDistance(rect, radius, point) {
  const center = rectCenter(rect)
  const qx = Math.abs(point.x - center.x) - (rect.width / 2 - radius)
  const qy = Math.abs(point.y - center.y) - (rect.height / 2 - radius)
  const outside = Math.hypot(Math.max(qx, 0), Math.max(qy, 0))
  return outside + Math.min(Math.max(qx, qy), 0) - radius
}

// punto del borde del rectangulo redondeado por donde cruza la recta que va del centro del rectangulo hacia un punto
// si ese punto queda dentro del rectangulo, se devuelve el mismo punto, no se pasa de ahi
export function rectEdgePoint(rect, radius, toward) {
  const center = rectCenter(rect)
  if (roundedRectDistance(rect, radius, toward) <= 0) {
    return { x: toward.x, y: toward.y }
  }
  let inside = 0
  let outside = 1
  for (let i = 0; i < 32; i += 1) {
    const middle = (inside + outside) / 2
    const point = { x: center.x + (toward.x - center.x) * middle, y: center.y + (toward.y - center.y) * middle }
    if (roundedRectDistance(rect, radius, point) <= 0) {
      inside = middle
    } else {
      outside = middle
    }
  }
  return { x: center.x + (toward.x - center.x) * inside, y: center.y + (toward.y - center.y) * inside }
}

// --- opacidad y color ---

export function fadeOpacity(elapsedMs) {
  return clamp(1 - elapsedMs / FADE_MS, 0, 1)
}

// opacidad de entrada segun la edad real de la pista, 0 antes del retraso y 1 al terminar el fundido
export function fadeInOpacity(ageSeconds) {
  return clamp((ageSeconds - BOX_DELAY_SECONDS) / (FADE_IN_MS / 1000), 0, 1)
}

export function mixColor(from, to, t) {
  const mixed = from.map((value, index) => Math.round(value + (to[index] - value) * clamp(t, 0, 1)))
  return `rgb(${mixed[0]}, ${mixed[1]}, ${mixed[2]})`
}

// --- estado de las pistas en el navegador ---

function isConfirmedState(state) {
  return state === 'confirmada' || state === 'perdiendo'
}

// une un mensaje del canal con lo que ya se dibuja, devuelve las pistas nuevas y las recien confirmadas
export function applyTrackingMessage(tracks, message, now) {
  const next = {}
  const newlyConfirmed = []
  const video = { ancho: message.ancho, alto: message.alto }
  const present = new Set()

  for (const track of message.pistas || []) {
    present.add(track.id)
    const previous = tracks[track.id]
    const confirmed = isConfirmedState(track.estado)
    let confirmedAt = previous ? previous.confirmedAt : null
    if (confirmed && confirmedAt === null) {
      // una pista que ya llega confirmada, la pagina se abrio despues, aparece cerrada, sin animacion
      confirmedAt = previous ? now : now - CLOSE_MS
      newlyConfirmed.push(track.id)
    }
    let fadingSince = previous ? previous.fadingSince : null
    if (track.estado === 'perdiendo' && fadingSince === null) {
      fadingSince = now
    }
    next[track.id] = {
      id: track.id,
      bbox: track.bbox,
      // especie de la pista, solo existe cuando se confirma
      clase: track.clase || null,
      state: track.estado,
      ageAtReceive: track.edad,
      receivedAt: now,
      confirmedAt,
      fadingSince,
      video,
    }
  }

  // lo que ya no viene en el mensaje se desvanece donde quedo
  for (const [id, track] of Object.entries(tracks)) {
    if (!present.has(Number(id))) {
      next[id] = track.fadingSince === null ? { ...track, fadingSince: now } : track
    }
  }
  return { tracks: next, newlyConfirmed }
}

// sin mensajes nuevos por un rato, video detenido o conexion caida, los recuadros se desvanecen y se quitan los terminados
export function settleTracks(tracks, now) {
  const next = {}
  for (const [id, track] of Object.entries(tracks)) {
    let current = track
    if (current.fadingSince === null && now - current.receivedAt > STALE_MS) {
      current = { ...current, fadingSince: now }
    }
    if (current.fadingSince !== null && now - current.fadingSince >= FADE_MS) {
      continue
    }
    next[id] = current
  }
  return next
}

export function trackAge(track, now) {
  const end = track.fadingSince === null ? now : Math.min(now, track.fadingSince)
  return track.ageAtReceive + Math.max(0, end - track.receivedAt) / 1000
}

// todo lo necesario para dibujar el recuadro de una pista en este instante, dada su caja ya suavizada
export function boxFrame(track, box, viewport, now) {
  const age = trackAge(track, now)
  const opacity = Math.min(
    fadeInOpacity(age),
    track.fadingSince === null ? 1 : fadeOpacity(now - track.fadingSince),
  )
  if (opacity <= 0) {
    return null
  }
  const rect = boxRect(box, viewport)
  if (!rect) {
    return null
  }
  const closing = closeProgress(track.confirmedAt, now)
  return {
    id: track.id,
    clase: track.clase,
    rect,
    opacity,
    color: mixColor(ANALYZING_COLOR, CONFIRMED_COLOR, closing),
    closed: closing >= 1,
  }
}

// --- que recuadros se ven ---

// con una ficha abierta solo se dibuja su especie, en todos sus individuos, una pista sin confirmar no tiene especie
// y no se dibuja, sin ficha se dibuja todo como antes, asi se ve el analisis y la confirmacion que abre la primera ficha
export function isBoxShown(clase, selectedCode) {
  if (selectedCode === null || selectedCode === undefined) {
    return true
  }
  return clase === selectedCode
}

// solo filtra lo que se dibuja, el seguimiento y el suavizado siguen para todas las pistas
export function visibleFrames(frames, selectedCode) {
  return frames.filter((frame) => isBoxShown(frame.clase, selectedCode))
}
