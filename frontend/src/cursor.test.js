import { afterEach, beforeEach, describe, expect, it, vi } from 'vitest'
import { CURSOR_HIDDEN_CLASS, CURSOR_IDLE_MS, watchCursor } from './cursor.js'

// elemento simulado, vitest corre sin navegador, solo hace falta la lista de clases y los eventos
function fakeElement() {
  const classes = new Set()
  const listeners = new Map()
  return {
    classList: {
      add: (name) => classes.add(name),
      remove: (name) => classes.delete(name),
      contains: (name) => classes.has(name),
    },
    addEventListener: (name, handler) => listeners.set(name, handler),
    removeEventListener: (name, handler) => {
      if (listeners.get(name) === handler) {
        listeners.delete(name)
      }
    },
    move: (x, y, name = 'pointermove') => listeners.get(name)?.({ screenX: x, screenY: y }),
    hidden: () => classes.has(CURSOR_HIDDEN_CLASS),
    listening: () => listeners.size,
  }
}

describe('el cursor se ve al moverlo y se oculta tras 3 s quieto', () => {
  let element
  let stop

  beforeEach(() => {
    vi.useFakeTimers()
    element = fakeElement()
    stop = watchCursor(element)
  })

  afterEach(() => {
    stop()
    vi.useRealTimers()
  })

  it('el tiempo sin moverlo es de 3 s', () => {
    expect(CURSOR_IDLE_MS).toBe(3000)
  })

  it('parte oculto, para que el quiosco no muestre un cursor suelto', () => {
    expect(element.hidden()).toBe(true)
  })

  it('aparece con un movimiento y se oculta a los 3 s, no antes', () => {
    element.move(100, 100)
    expect(element.hidden()).toBe(false)
    vi.advanceTimersByTime(2999)
    expect(element.hidden()).toBe(false)
    vi.advanceTimersByTime(1)
    expect(element.hidden()).toBe(true)
  })

  it('moverlo antes de los 3 s alarga la espera desde el ultimo movimiento', () => {
    element.move(100, 100)
    vi.advanceTimersByTime(2900)
    element.move(101, 100)
    vi.advanceTimersByTime(2900)
    expect(element.hidden()).toBe(false)
    vi.advanceTimersByTime(100)
    expect(element.hidden()).toBe(true)
  })

  it('reaparece con el minimo movimiento, aunque sea de un pixel', () => {
    element.move(100, 100)
    vi.advanceTimersByTime(CURSOR_IDLE_MS)
    expect(element.hidden()).toBe(true)
    element.move(100, 101, 'mousemove')
    expect(element.hidden()).toBe(false)
  })

  it('un evento sin cambio de posicion no cuenta, chromium los manda cuando la pagina cambia bajo el mouse', () => {
    element.move(100, 100)
    vi.advanceTimersByTime(CURSOR_IDLE_MS)
    element.move(100, 100)
    element.move(100, 100, 'mousemove')
    expect(element.hidden()).toBe(true)
  })

  it('muchos movimientos dejan un solo temporizador', () => {
    for (let x = 0; x < 60; x += 1) {
      element.move(x, 0)
    }
    expect(vi.getTimerCount()).toBe(1)
  })

  it('al dejar de escuchar no queda ningun temporizador ni escucha', () => {
    element.move(100, 100)
    stop()
    expect(vi.getTimerCount()).toBe(0)
    expect(element.listening()).toBe(0)
    expect(element.hidden()).toBe(false)
  })
})
