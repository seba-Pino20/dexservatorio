// cursor del mouse en la pantalla del visitante, se ve mientras se mueve y se oculta solo tras un rato quieto
// la clase cursor-hidden en el elemento raiz lo oculta con css, el panel /admin no carga este archivo

export const CURSOR_IDLE_MS = 3000 // tiempo sin mover el mouse antes de ocultar el cursor
export const CURSOR_HIDDEN_CLASS = 'cursor-hidden'
const MOVE_EVENTS = ['pointermove', 'mousemove']

// posicion del evento en la pantalla, sin ella se usa la de la ventana
function positionOf(event) {
  const x = event.screenX ?? event.clientX
  const y = event.screenY ?? event.clientY
  return typeof x === 'number' && typeof y === 'number' ? `${x},${y}` : null
}

// parte oculto, asi el quiosco no muestra un cursor suelto, y aparece al primer movimiento
// chromium manda mousemove falsos cuando la pagina cambia bajo un mouse quieto, por eso solo cuenta si cambio la posicion
// un solo temporizador, al vencer revisa cuanto paso desde el ultimo movimiento y si falta vuelve a esperar
export function watchCursor(element, {
  idleMs = CURSOR_IDLE_MS,
  now = () => Date.now(),
  setTimer = (callback, ms) => setTimeout(callback, ms),
  clearTimer = (id) => clearTimeout(id),
} = {}) {
  let lastMove = 0
  let lastPosition = null
  let timer = null

  element.classList.add(CURSOR_HIDDEN_CLASS)

  function check() {
    timer = null
    const left = idleMs - (now() - lastMove)
    if (left > 0) {
      timer = setTimer(check, left)
      return
    }
    element.classList.add(CURSOR_HIDDEN_CLASS)
  }

  function onMove(event) {
    const position = positionOf(event)
    if (position !== null && position === lastPosition) {
      return
    }
    lastPosition = position
    lastMove = now()
    element.classList.remove(CURSOR_HIDDEN_CLASS)
    if (timer === null) {
      timer = setTimer(check, idleMs)
    }
  }

  for (const name of MOVE_EVENTS) {
    element.addEventListener(name, onMove, { passive: true })
  }

  return () => {
    for (const name of MOVE_EVENTS) {
      element.removeEventListener(name, onMove)
    }
    if (timer !== null) {
      clearTimer(timer)
      timer = null
    }
    element.classList.remove(CURSOR_HIDDEN_CLASS)
  }
}
