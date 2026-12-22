// modo desfile, con 2 o mas aves a la vista salen una por una, cada una con su ficha, en el orden en que llegaron
// al terminar una vuelta el desfile empieza de nuevo por la primera, mientras sigan varias a la vista
// aqui esta la parte pura, orden, cuando cambiar y a cual, sin react ni reloj propio, el tiempo entra por parametro
// con 0 o 1 ave el desfile esta apagado y la ficha la maneja carousel.js como siempre
import { FINAL_CURSOR_HOLD_MS, SWEEP_MS, TYPING_MAX_MS } from './escritura.js'
import { TRAVEL_MS, TRAVEL_START_MS } from './secuencia.js'
import { TIME_SCALE } from './tiempo.js'

// ----------------------------------------------------------------------------------------------------------
// ajustes del desfile, milisegundos a velocidad normal, con lento=4 en la direccion todo dura 4 veces mas
export const PARADE_MIN_BIRDS = 2 // desde cuantas aves a la vista se enciende
export const PARADE_DWELL_MS = 6000 // cuanto se ve cada ficha, contado desde que llega el trazo
export const FICHA_OUT_MS = 300 // salida de la ficha, fundido y leve desplazamiento, antes de la siguiente
export const PARADE_TICK_MS = 50 // cada cuanto se mira si toca pasar a la siguiente ave
// ----------------------------------------------------------------------------------------------------------

// lo minimo que dura una ficha, la llegada del trazo, el barrido, la escritura completa y el cursor del final,
// asi una ficha nunca se cambia a medio escribir aunque se baje PARADE_DWELL_MS
export const PARADE_FLOOR_MS = TRAVEL_START_MS + TRAVEL_MS + SWEEP_MS + TYPING_MAX_MS + FINAL_CURSOR_HOLD_MS

export function createParadeState() {
  return {
    order: [], // codigos en orden de llegada, solo los que siguen a la vista
    byCode: {}, // ultimos datos de cada ave a la vista
    currentCode: null, // ave cuya ficha se ve
    current: null, // sus datos, se guardan aunque salga de la vista para que la ficha pueda irse con ellos
    shownAt: 0, // cuando empezo a verse la ficha actual
    leavingAt: null, // cuando empezo la salida de la ficha, null si no se esta yendo
    nextCode: null, // la que entra al terminar la salida
    entries: 0, // sube cada vez que el desfile pone una ficha, app lo usa para lanzar el trazo
  }
}

export function isParadeActive(state) {
  return state.order.length >= PARADE_MIN_BIRDS
}

// la que sigue a fromCode en el orden de llegada, si no queda ninguna despues se vuelve a la primera y la vuelta
// termino, si fromCode ya salio de la vista se usa el lugar que tenia en el orden anterior
function followingCode(previousOrder, fromCode, order) {
  let position = order.indexOf(fromCode) + 1
  if (position === 0) {
    const previousIndex = previousOrder.indexOf(fromCode)
    position = order.filter((code) => {
      const index = previousOrder.indexOf(code)
      return index !== -1 && index < previousIndex
    }).length
  }
  if (position < order.length) {
    return { code: order[position], wrapped: false }
  }
  return { code: order[0], wrapped: true }
}

// empieza la salida de la ficha actual, si era la ultima de la vuelta la que entra es la primera
function startLeaving(state, previousOrder, now) {
  const { code } = followingCode(previousOrder, state.currentCode, state.order)
  return { ...state, leavingAt: now, nextCode: code }
}

// pone la ficha de code, la cuenta en entries para que app lance el trazo
function showBird(state, code, now) {
  return {
    ...state,
    currentCode: code,
    current: state.byCode[code],
    shownAt: now,
    leavingAt: null,
    nextCode: null,
    entries: state.entries + 1,
  }
}

// actualiza con lo que llega de /api/aves, las que siguen conservan su lugar, las nuevas van al final en el orden
// de la lista, y las que salieron se quitan, si la que salio es la que se ve, su ficha se va y entra la siguiente
export function updateParadeBirds(state, birds, now) {
  const list = Array.isArray(birds) ? birds.filter((bird) => bird && bird.codigo_clase) : []
  const byCode = {}
  list.forEach((bird) => {
    if (!byCode[bird.codigo_clase]) {
      byCode[bird.codigo_clase] = bird
    }
  })
  const kept = state.order.filter((code) => byCode[code])
  const added = Object.keys(byCode).filter((code) => !state.order.includes(code))
  const order = [...kept, ...added]
  const base = { ...state, order, byCode }

  // sin desfile solo se recuerda cual es la ficha, para que al encenderse siga la que ya se veia
  if (order.length < PARADE_MIN_BIRDS) {
    const onlyCode = order.length === 1 ? order[0] : null
    return {
      ...base,
      currentCode: onlyCode,
      current: onlyCode ? byCode[onlyCode] : null,
      shownAt: onlyCode === state.currentCode ? state.shownAt : now,
      leavingAt: null,
      nextCode: null,
    }
  }

  // se enciende con dos aves que llegan juntas, empieza por la primera en llegar
  if (state.currentCode === null) {
    return { ...base, currentCode: order[0], current: byCode[order[0]], shownAt: now, leavingAt: null, nextCode: null }
  }

  const currentStays = Boolean(byCode[state.currentCode])
  const current = currentStays ? byCode[state.currentCode] : state.current

  if (state.leavingAt !== null) {
    // ya se esta yendo, solo se corrige la siguiente si tambien salio de la vista
    if (byCode[state.nextCode]) {
      return { ...base, current }
    }
    const { code } = followingCode(state.order, state.nextCode, order)
    return { ...base, current, nextCode: code }
  }

  if (!currentStays) {
    // la que se veia salio de la vista, su ficha se va con la transicion normal y entra la que le seguia
    return startLeaving({ ...base, current }, state.order, now)
  }

  return { ...base, current }
}

// pasa a la siguiente cuando la ficha actual cumplio su tiempo y no se esta escribiendo, primero la ficha se va
// durante FICHA_OUT_MS y recien ahi entra la siguiente, despues de la ultima vuelve la primera
export function nextParadeBird(state, now, { minMs = paradeDwellMs(), typing = false, scale = TIME_SCALE } = {}) {
  if (!isParadeActive(state)) {
    return state
  }
  if (state.leavingAt !== null) {
    if (now - state.leavingAt < FICHA_OUT_MS * scale) {
      return state
    }
    return showBird(state, state.byCode[state.nextCode] ? state.nextCode : state.order[0], now)
  }
  if (typing || now - state.shownAt < minMs) {
    return state
  }
  return startLeaving(state, state.order, now)
}

// cuanto dura cada ficha desde que empieza el trazo, la llegada mas PARADE_DWELL_MS, y nunca menos de lo que tarda
// en escribirse completa
export function paradeDwellMs(scale = TIME_SCALE) {
  return Math.max(TRAVEL_START_MS + TRAVEL_MS + PARADE_DWELL_MS, PARADE_FLOOR_MS) * scale
}

// para el indicador, que numero es la ficha que se ve y cuantas hay, mientras una ficha se va porque su ave salio
// de la vista ya no esta en el orden, y se muestra el numero de la que viene
export function paradeProgress(state) {
  const total = state.order.length
  let index = state.order.indexOf(state.currentCode)
  if (index === -1) {
    index = state.order.indexOf(state.nextCode)
  }
  return { index: index === -1 ? 0 : index + 1, total }
}

// recuadro desde donde sale el trazo hacia la ficha, la pista confirmada mas grande de la especie y, a igual
// tamano, la mas antigua, la misma regla que se usaba para el lado de la ficha
export function pickParadeFrame(frames, code) {
  let best = null
  for (const frame of frames || []) {
    if (!frame || frame.clase !== code || !frame.closed) {
      continue
    }
    const area = frame.rect.width * frame.rect.height
    const bestArea = best ? best.rect.width * best.rect.height : -1
    if (area > bestArea || (area === bestArea && frame.id < best.id)) {
      best = frame
    }
  }
  return best
}

// variable de CSS con el tiempo de salida, aparte de animationVariables para no mezclar el desfile con la ficha sola
export function paradeVariables(scale = TIME_SCALE) {
  return { '--ficha-out-ms': `${FICHA_OUT_MS * scale}ms` }
}
