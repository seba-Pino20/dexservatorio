// fundido de la foto y regla de cuando se vuelve a animar la ficha, los tiempos de la escritura
// estan en escritura.js, todos se pasan al CSS como variables, asi que se cambian solo en esos dos archivos

import { CURSOR_BLINK_MS, SWEEP_MS } from './escritura.js'
import { TIME_SCALE } from './tiempo.js'

// la foto del recorte aparece con un fundido al inicio
export const PHOTO_FADE_MS = 400

// lo que muestra el panel de la ficha cuando no hay ninguna ave a la vista
export const EMPTY_TITLE = 'Observa el humedal'
export const EMPTY_TEXT = 'Cuando aparezca un ave, aquí verás quién es.'

// el mensaje sin aves sigue a la vista mientras la ficha de un ave recien confirmada espera el trazo, asi el panel
// no queda vacio, en el cambio de ave del desfile, swap, no se muestra porque hay aves a la vista
export function showsEmptyMessage({ visible, held = false, swap = false }) {
  return !visible || (held && !swap)
}

// variables de CSS con los tiempos, para que el CSS y el JavaScript usen los mismos numeros
// con el factor de camara lenta, lento=4 en la direccion, todos los tiempos se multiplican
export function animationVariables(scale = TIME_SCALE) {
  return {
    '--sweep-ms': `${SWEEP_MS * scale}ms`,
    '--photo-fade-ms': `${PHOTO_FADE_MS * scale}ms`,
    '--blink-ms': `${CURSOR_BLINK_MS * scale}ms`,
  }
}

export function prefersReducedMotion(win = typeof window === 'undefined' ? null : window) {
  if (!win || typeof win.matchMedia !== 'function') {
    return false
  }
  return Boolean(win.matchMedia('(prefers-reduced-motion: reduce)').matches)
}

// la animacion corre cuando aparece una ave, o cuando cambia a otra, y no cuando la ficha solo se actualiza
// la clave sube en cada aparicion, el componente se vuelve a crear con esa clave y la animacion empieza de nuevo
// si la ave aparece porque una pista se acaba de confirmar, hay una secuencia, destello y trazo viajero, y la ficha
// queda en espera, held, hasta que el trazo llega, cada secuencia se usa una sola vez
// en el modo desfile la ficha cambia de una ave a otra con su propio trazo, sequence.parade, que solo sirve para
// la especie a la que apunta, asi un trazo que sobro no se usa con otra ave
export function nextEntry(previous, code, sequence = null) {
  if (previous.code === code) {
    return previous
  }
  if (code === null) {
    return { ...previous, code: null, held: false }
  }
  const fitsChange = previous.code === null || (sequence !== null && sequence.parade === true && sequence.code === code)
  const usesSequence = fitsChange && sequence !== null && sequence.id !== previous.sequenceId
  return {
    code,
    key: previous.key + 1,
    held: usesSequence,
    arriveAt: usesSequence ? sequence.arriveAt : 0,
    sequenceId: usesSequence ? sequence.id : previous.sequenceId,
  }
}