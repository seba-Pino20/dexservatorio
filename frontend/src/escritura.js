// escritura de la ficha, el marco aparece con un barrido de arriba hacia abajo y despues los textos se escriben
// letra por letra, como una maquina de escribir, con un cursor de bloque, aqui esta la parte pura, orden, tiempos y
// como partir un texto, sin react, para poder probarla con vitest, el dibujo lo hacen CSS y TypeText.jsx
import { TIME_SCALE } from './tiempo.js'

// ----------------------------------------------------------------------------------------------------------
// ajustes de la escritura, milisegundos a velocidad normal, con lento=4 en la direccion todo dura 4 veces mas
export const SWEEP_MS = 400 // barrido del marco, de arriba hacia abajo
export const MS_PER_CHAR = 25 // por letra, en nombres y campos
export const MS_PER_CHAR_DESCRIPTION = 10 // por letra, en la descripcion, mas rapida para que no sea eterna
export const ELEMENT_GAP_MS = 40 // pausa entre un texto y el siguiente, con el cursor parpadeando
export const CURSOR_BLINK_MS = 530 // un parpadeo completo del cursor
export const FINAL_CURSOR_HOLD_MS = 700 // cuanto sigue parpadeando el cursor al terminar todo
export const TYPING_MAX_MS = 3000 // lo que puede durar la escritura, con el barrido, la ultima letra sale a los 3,4 s
// ----------------------------------------------------------------------------------------------------------

// orden en que se escribe, el mismo de la ficha de arriba hacia abajo, el dato curioso se escribe mas rapido
// la familia no se muestra, sigue en la base y en el panel de administracion
export const TYPED_ORDER = [
  'nombre',
  'alimentacion_etiqueta',
  'alimentacion',
  'habitat_etiqueta',
  'habitat',
  'estado_etiqueta',
  'estado',
  'descripcion_etiqueta',
  'descripcion',
  'cientifico',
]

// preguntas de la ficha, habla el ave, son textos fijos de la interfaz y no se guardan en la base
export const FICHA_LABELS = {
  alimentacion: '¿Qué como?',
  habitat: '¿Dónde vivo?',
  estado: '¿Cómo estoy?',
  descripcion: '¿Sabías que...?',
}

// globo de la foto, une la ficha con el recuadro del video
export const PHOTO_CAPTION = '¡Búscame en el recuadro!'

function rateOf(key) {
  return key.startsWith('descripcion') ? MS_PER_CHAR_DESCRIPTION : MS_PER_CHAR
}

// lo que se escribe para un ave, en el orden de TYPED_ORDER
export function typedTexts(bird) {
  return {
    nombre: bird.nombre_comun || '',
    alimentacion_etiqueta: FICHA_LABELS.alimentacion,
    alimentacion: bird.alimentacion || '',
    habitat_etiqueta: FICHA_LABELS.habitat,
    habitat: bird.habitat || '',
    estado_etiqueta: FICHA_LABELS.estado,
    estado: bird.estado_conservacion || '',
    descripcion_etiqueta: FICHA_LABELS.descripcion,
    descripcion: bird.descripcion || '',
    cientifico: bird.nombre_cientifico || '',
  }
}

// cuando empieza cada texto y a que velocidad, si lo escrito a la velocidad pedida no cabe en TYPING_MAX_MS, todas
// las velocidades se bajan en la misma proporcion, la descripcion sigue siendo 2,5 veces mas rapida, asi la ficha
// termina a tiempo aunque el texto sea largo, cada texto trae cuanto tiempo mantiene el cursor al terminar
export function typingPlan(texts, scale = TIME_SCALE) {
  const keys = TYPED_ORDER.filter((key) => (texts[key] || '').length > 0)
  const natural = keys.reduce((sum, key) => sum + texts[key].length * rateOf(key), 0)
  const gaps = Math.max(0, keys.length - 1) * ELEMENT_GAP_MS
  const factor = natural + gaps > TYPING_MAX_MS ? (TYPING_MAX_MS - gaps) / natural : 1

  const items = {}
  let cursor = SWEEP_MS
  keys.forEach((key, index) => {
    const msPerChar = rateOf(key) * factor
    const isLast = index === keys.length - 1
    items[key] = {
      length: texts[key].length,
      start: cursor * scale,
      msPerChar: msPerChar * scale,
      hold: (isLast ? FINAL_CURSOR_HOLD_MS : ELEMENT_GAP_MS) * scale,
    }
    cursor += texts[key].length * msPerChar + ELEMENT_GAP_MS
  })
  const typingEndMs = (cursor - ELEMENT_GAP_MS) * scale
  return { items, factor, typingEndMs: keys.length ? typingEndMs : SWEEP_MS * scale }
}

// red de seguridad, si por cualquier motivo las animaciones de las letras no dejan el texto completo, al pasar el
// tiempo previsto, mas un margen, se fuerza a mostrarlo entero, fases, 0 escribiendo, 1 texto completo forzado, el
// cursor del final aun puede parpadear, 2 todo terminado, sin cursor, una interrupcion deja el texto completo al tiro
export const SAFETY_MARGIN_MS = 150

export function typingPhase(elapsedMs, typingEndMs, interrupted = false, scale = TIME_SCALE) {
  if (interrupted) {
    return 2
  }
  if (elapsedMs >= typingEndMs + (FINAL_CURSOR_HOLD_MS + SAFETY_MARGIN_MS) * scale) {
    return 2
  }
  return elapsedMs >= typingEndMs + SAFETY_MARGIN_MS * scale ? 1 : 0
}

// el reloj de la escritura de una ficha parte una sola vez, si llegan datos nuevos de la misma ave, cambia el objeto o el
// plan, no se reinicia, solo cambiar de ave, otra clave, empieza de nuevo
export function typingStartFor(state, key, now) {
  return state && state.key === key ? state : { key, startedAt: now }
}

// cuando aparece la letra numero index de un texto, contado desde que aparece la ficha
export function charTime(item, index) {
  return item.start + index * item.msPerChar
}

// parte un texto en palabras y espacios, con el numero de cada letra, cada palabra va en un bloque que no se corta
// asi el texto se acomoda igual que sin escribir y el salto de linea no cambia mientras aparecen las letras
export function splitForTyping(text) {
  const parts = []
  let index = 0
  let word = null
  for (const ch of Array.from(text || '')) {
    if (ch === ' ') {
      word = null
      parts.push({ space: true, ch, i: index })
    } else {
      if (!word) {
        word = { space: false, chars: [] }
        parts.push(word)
      }
      word.chars.push({ ch, i: index })
    }
    index += 1
  }
  return { parts, length: index }
}
