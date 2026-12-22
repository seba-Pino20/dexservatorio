import { describe, expect, it } from 'vitest'
import {
  FICHA_OUT_MS,
  PARADE_DWELL_MS,
  PARADE_FLOOR_MS,
  createParadeState,
  isParadeActive,
  nextParadeBird,
  paradeDwellMs,
  paradeProgress,
  paradeVariables,
  pickParadeFrame,
  updateParadeBirds,
} from './desfile.js'
import { DEMO_SPECIES, getDemoParadeTracking, getDemoResponse, getDemoTrackingFor, readDemoParade } from './demoData.js'

const bird = (code) => ({ codigo_clase: code, nombre_comun: code })
const list = (...codes) => codes.map(bird)
const DWELL = 10000

// pasa el tiempo de la ficha y la salida completa, devuelve el estado con la siguiente ficha ya puesta
function advance(state, now, options = {}) {
  const leaving = nextParadeBird(state, now, { minMs: DWELL, scale: 1, ...options })
  return nextParadeBird(leaving, now + FICHA_OUT_MS, { minMs: DWELL, scale: 1, ...options })
}

describe('encendido y apagado', () => {
  it('con cero o una ave no hay desfile', () => {
    const empty = updateParadeBirds(createParadeState(), [], 0)
    expect(isParadeActive(empty)).toBe(false)
    const one = updateParadeBirds(empty, list('cisne'), 0)
    expect(isParadeActive(one)).toBe(false)
    expect(one.currentCode).toBe('cisne')
  })

  it('con una sola ave nunca cambia ni se va', () => {
    const one = updateParadeBirds(createParadeState(), list('cisne'), 0)
    expect(nextParadeBird(one, 999999, { minMs: DWELL, scale: 1 })).toBe(one)
  })

  it('de 1 a 2 se enciende y sigue la ficha que ya se veia, sin reiniciar su tiempo', () => {
    const one = updateParadeBirds(createParadeState(), list('cisne'), 1000)
    const two = updateParadeBirds(one, list('tagua', 'cisne'), 4000)
    expect(isParadeActive(two)).toBe(true)
    expect(two.currentCode).toBe('cisne')
    expect(two.shownAt).toBe(1000)
    expect(two.order).toEqual(['cisne', 'tagua'])
    expect(two.leavingAt).toBeNull()
  })

  it('si llegan dos juntas empieza por la primera de la lista', () => {
    const two = updateParadeBirds(createParadeState(), list('loica', 'chucao'), 500)
    expect(two.currentCode).toBe('loica')
    expect(two.shownAt).toBe(500)
  })

  it('de 2 a 1 se apaga y la ficha queda en la que sigue a la vista', () => {
    const two = updateParadeBirds(createParadeState(), list('cisne', 'tagua'), 0)
    const one = updateParadeBirds(two, list('tagua'), 2000)
    expect(isParadeActive(one)).toBe(false)
    expect(one.currentCode).toBe('tagua')
    expect(one.leavingAt).toBeNull()
  })

  it('de 2 a 1 en plena salida se cancela la salida', () => {
    const two = updateParadeBirds(createParadeState(), list('cisne', 'tagua'), 0)
    const leaving = nextParadeBird(two, DWELL, { minMs: DWELL, scale: 1 })
    expect(leaving.leavingAt).toBe(DWELL)
    const one = updateParadeBirds(leaving, list('cisne'), DWELL + 100)
    expect(one.leavingAt).toBeNull()
    expect(one.currentCode).toBe('cisne')
  })

  it('con cero aves no queda ficha', () => {
    const two = updateParadeBirds(createParadeState(), list('cisne', 'tagua'), 0)
    const none = updateParadeBirds(two, [], 100)
    expect(none.currentCode).toBeNull()
    expect(none.current).toBeNull()
    expect(paradeProgress(none)).toEqual({ index: 0, total: 0 })
  })
})

describe('orden estable', () => {
  it('el orden es el de llegada aunque la api cambie el orden de su lista', () => {
    let state = updateParadeBirds(createParadeState(), list('cisne'), 0)
    state = updateParadeBirds(state, list('tagua', 'cisne'), 1000)
    state = updateParadeBirds(state, list('queltehue', 'tagua', 'cisne'), 2000)
    expect(state.order).toEqual(['cisne', 'tagua', 'queltehue'])
    state = updateParadeBirds(state, list('cisne', 'queltehue', 'tagua'), 3000)
    expect(state.order).toEqual(['cisne', 'tagua', 'queltehue'])
  })

  it('un refresco con las mismas aves no cambia la ficha ni su tiempo', () => {
    const state = updateParadeBirds(createParadeState(), list('cisne', 'tagua', 'loica'), 0)
    const again = updateParadeBirds(state, list('loica', 'cisne', 'tagua'), 900)
    expect(again.currentCode).toBe('cisne')
    expect(again.shownAt).toBe(0)
    expect(again.leavingAt).toBeNull()
  })

  it('se queda con los datos nuevos del ave que se ve', () => {
    const state = updateParadeBirds(createParadeState(), list('cisne', 'tagua'), 0)
    const updated = updateParadeBirds(state, [{ ...bird('cisne'), miniatura: 'x' }, bird('tagua')], 900)
    expect(updated.current.miniatura).toBe('x')
  })
})

describe('aves que entran y salen', () => {
  it('una ave nueva va al final y no interrumpe a la actual', () => {
    const state = updateParadeBirds(createParadeState(), list('cisne', 'tagua'), 0)
    const more = updateParadeBirds(state, list('cisne', 'tagua', 'chucao'), 3000)
    expect(more.order).toEqual(['cisne', 'tagua', 'chucao'])
    expect(more.currentCode).toBe('cisne')
    expect(more.leavingAt).toBeNull()
    expect(more.shownAt).toBe(0)
  })

  it('si sale otra ave se quita del ciclo sin cortar la ficha actual', () => {
    const state = updateParadeBirds(createParadeState(), list('cisne', 'tagua', 'loica'), 0)
    const less = updateParadeBirds(state, list('cisne', 'loica'), 3000)
    expect(less.order).toEqual(['cisne', 'loica'])
    expect(less.currentCode).toBe('cisne')
    expect(less.leavingAt).toBeNull()
    expect(advance(less, DWELL).currentCode).toBe('loica')
  })

  it('si sale la que se ve, su ficha se va con sus datos y entra la que le seguia', () => {
    let state = updateParadeBirds(createParadeState(), list('cisne', 'tagua', 'loica'), 0)
    state = advance(state, DWELL)
    expect(state.currentCode).toBe('tagua')
    const gone = updateParadeBirds(state, list('cisne', 'loica'), 12000)
    expect(gone.leavingAt).toBe(12000)
    expect(gone.current.codigo_clase).toBe('tagua')
    expect(gone.nextCode).toBe('loica')
    expect(nextParadeBird(gone, 12000 + FICHA_OUT_MS - 1, { scale: 1 })).toBe(gone)
    const next = nextParadeBird(gone, 12000 + FICHA_OUT_MS, { scale: 1 })
    expect(next.currentCode).toBe('loica')
    expect(next.shownAt).toBe(12000 + FICHA_OUT_MS)
  })

  it('si durante la salida tambien sale la siguiente, entra la que viene despues', () => {
    const state = updateParadeBirds(createParadeState(), list('cisne', 'tagua', 'loica'), 0)
    const leaving = nextParadeBird(state, DWELL, { minMs: DWELL, scale: 1 })
    expect(leaving.nextCode).toBe('tagua')
    const fixed = updateParadeBirds(leaving, list('cisne', 'loica'), DWELL + 100)
    expect(fixed.nextCode).toBe('loica')
    expect(nextParadeBird(fixed, DWELL + FICHA_OUT_MS, { scale: 1 }).currentCode).toBe('loica')
  })
})

describe('ciclo', () => {
  it('pasan todas en orden y la vuelta empieza de nuevo por la primera', () => {
    let state = updateParadeBirds(createParadeState(), list('cisne', 'tagua', 'loica'), 0)
    const seen = [state.currentCode]
    for (let i = 0; i < 4; i += 1) {
      state = advance(state, state.shownAt + DWELL)
      seen.push(state.currentCode)
    }
    expect(seen).toEqual(['cisne', 'tagua', 'loica', 'cisne', 'tagua'])
    expect(state.entries).toBe(4)
  })

  it('antes de cumplir el tiempo no pasa nada', () => {
    const state = updateParadeBirds(createParadeState(), list('cisne', 'tagua'), 0)
    expect(nextParadeBird(state, DWELL - 1, { minMs: DWELL, scale: 1 })).toBe(state)
  })

  it('primero se va la ficha y la siguiente entra cuando termina la salida', () => {
    const state = updateParadeBirds(createParadeState(), list('cisne', 'tagua'), 0)
    const leaving = nextParadeBird(state, DWELL, { minMs: DWELL, scale: 1 })
    expect(leaving.currentCode).toBe('cisne')
    expect(leaving.leavingAt).toBe(DWELL)
    expect(leaving.nextCode).toBe('tagua')
    expect(leaving.entries).toBe(0)
    const entered = nextParadeBird(leaving, DWELL + FICHA_OUT_MS, { minMs: DWELL, scale: 1 })
    expect(entered.currentCode).toBe('tagua')
    expect(entered.leavingAt).toBeNull()
    expect(entered.entries).toBe(1)
  })

  it('el indicador dice que numero es y cuantas hay', () => {
    let state = updateParadeBirds(createParadeState(), list('cisne', 'tagua', 'loica', 'queltehue', 'chucao'), 0)
    expect(paradeProgress(state)).toEqual({ index: 1, total: 5 })
    state = advance(state, DWELL)
    expect(paradeProgress(state)).toEqual({ index: 2, total: 5 })
  })

  it('mientras se va una ficha cuya ave salio, el indicador muestra la que viene', () => {
    const state = updateParadeBirds(createParadeState(), list('cisne', 'tagua', 'loica'), 0)
    const gone = updateParadeBirds(state, list('tagua', 'loica'), 100)
    expect(paradeProgress(gone)).toEqual({ index: 1, total: 2 })
  })
})

describe('fin de la vuelta, sin resumen', () => {
  it('la ultima ficha de la vuelta se va con su salida y entra directo la primera', () => {
    let state = updateParadeBirds(createParadeState(), list('cisne', 'tagua'), 0)
    state = advance(state, DWELL)
    const leaving = nextParadeBird(state, state.shownAt + DWELL, { minMs: DWELL, scale: 1 })
    expect(leaving.currentCode).toBe('tagua')
    expect(leaving.nextCode).toBe('cisne')
    const entered = nextParadeBird(leaving, leaving.leavingAt + FICHA_OUT_MS, { scale: 1 })
    expect(entered.currentCode).toBe('cisne')
    expect(entered.current).not.toBeNull()
  })

  it('al empezar otra vuelta el indicador vuelve a 1', () => {
    let state = updateParadeBirds(createParadeState(), list('cisne', 'tagua', 'loica'), 0)
    for (let i = 0; i < 3; i += 1) {
      state = advance(state, state.shownAt + DWELL)
    }
    expect(state.currentCode).toBe('cisne')
    expect(paradeProgress(state)).toEqual({ index: 1, total: 3 })
  })

  it('si sale la ultima ave de la vuelta mientras se ve, entra la primera', () => {
    let state = updateParadeBirds(createParadeState(), list('cisne', 'tagua', 'loica'), 0)
    state = advance(advance(state, DWELL), DWELL * 2 + FICHA_OUT_MS)
    expect(state.currentCode).toBe('loica')
    const gone = updateParadeBirds(state, list('cisne', 'tagua'), 30000)
    expect(gone.nextCode).toBe('cisne')
    expect(nextParadeBird(gone, 30000 + FICHA_OUT_MS, { scale: 1 }).currentCode).toBe('cisne')
  })

  it('una ave que llega a mitad de la vuelta sale antes de volver a la primera', () => {
    let state = updateParadeBirds(createParadeState(), list('cisne', 'tagua'), 0)
    state = updateParadeBirds(state, list('cisne', 'tagua', 'chucao'), 1000)
    state = advance(state, DWELL)
    state = advance(state, state.shownAt + DWELL)
    expect(state.currentCode).toBe('chucao')
  })
})

describe('escritura de la ficha', () => {
  it('no avanza mientras la ficha se escribe aunque se haya cumplido el tiempo', () => {
    const state = updateParadeBirds(createParadeState(), list('cisne', 'tagua'), 0)
    expect(nextParadeBird(state, DWELL * 3, { minMs: DWELL, typing: true, scale: 1 })).toBe(state)
    expect(nextParadeBird(state, DWELL * 3, { minMs: DWELL, typing: false, scale: 1 }).leavingAt).toBe(DWELL * 3)
  })

  it('cada ficha dura la llegada del trazo mas PARADE_DWELL_MS, y nunca menos que la escritura completa', () => {
    expect(PARADE_DWELL_MS).toBe(6000)
    expect(paradeDwellMs(1)).toBe(6470)
    expect(paradeDwellMs(1)).toBeGreaterThanOrEqual(PARADE_FLOOR_MS)
    expect(PARADE_FLOOR_MS).toBeGreaterThan(3400)
  })
})

describe('camara lenta (TIME_SCALE)', () => {
  it('el tiempo por ficha se multiplica por el factor', () => {
    expect(paradeDwellMs(4)).toBe(6470 * 4)
  })

  it('la salida de la ficha dura FICHA_OUT_MS por el factor', () => {
    const state = updateParadeBirds(createParadeState(), list('cisne', 'tagua'), 0)
    const leaving = nextParadeBird(state, DWELL, { minMs: DWELL, scale: 4 })
    expect(nextParadeBird(leaving, DWELL + FICHA_OUT_MS * 4 - 1, { scale: 4 })).toBe(leaving)
    expect(nextParadeBird(leaving, DWELL + FICHA_OUT_MS * 4, { scale: 4 }).currentCode).toBe('tagua')
  })

  it('la variable de CSS de la salida tambien se escala', () => {
    expect(paradeVariables(1)).toEqual({ '--ficha-out-ms': `${FICHA_OUT_MS}ms` })
    expect(paradeVariables(4)).toEqual({ '--ficha-out-ms': `${FICHA_OUT_MS * 4}ms` })
  })
})

describe('recuadro de donde sale el trazo', () => {
  const frame = (id, clase, width, closed = true) => ({ id, clase, closed, rect: { x: 0, y: 0, width, height: 10 } })

  it('elige la pista confirmada mas grande de la especie', () => {
    const frames = [frame(1, 'cisne', 50), frame(2, 'cisne', 80), frame(3, 'tagua', 200)]
    expect(pickParadeFrame(frames, 'cisne').id).toBe(2)
  })

  it('a igual tamano la mas antigua, y no usa pistas que aun se analizan', () => {
    const frames = [frame(5, 'cisne', 80), frame(4, 'cisne', 80), frame(9, 'cisne', 300, false)]
    expect(pickParadeFrame(frames, 'cisne').id).toBe(4)
  })

  it('sin recuadro de esa especie no hay trazo', () => {
    expect(pickParadeFrame([frame(1, 'tagua', 50)], 'cisne')).toBeNull()
    expect(pickParadeFrame(null, 'cisne')).toBeNull()
  })
})

describe('desfile de prueba del modo demostracion', () => {
  it('se activa con ?desfile=N entre 2 y 6, si no queda el modo de siempre', () => {
    expect(readDemoParade('?desfile=5')).toBe(5)
    expect(readDemoParade('')).toBe(0)
    expect(readDemoParade('?desfile=1')).toBe(0)
    expect(readDemoParade('?desfile=9')).toBe(0)
    expect(readDemoParade('?desfile=abc')).toBe(0)
  })

  it('entrega N aves y una pista por cada una, que se confirma con su especie', () => {
    expect(getDemoResponse(5).aves).toHaveLength(5)
    expect(getDemoResponse(0).aves).toHaveLength(6)
    const pistas = getDemoParadeTracking(10, 5).pistas
    expect(pistas).toHaveLength(5)
    expect(pistas.map((pista) => pista.clase)).toEqual(DEMO_SPECIES.slice(0, 5).map((s) => s.codigo_clase))
    expect(pistas.every((pista) => pista.estado === 'confirmada')).toBe(true)
  })

  it('las aves entran de a una y se analizan antes de confirmarse', () => {
    const early = getDemoParadeTracking(1, 5).pistas
    expect(early).toHaveLength(3)
    expect(early.every((pista) => pista.clase === null)).toBe(true)
  })

  it('sin desfile de prueba el seguimiento es el de siempre', () => {
    expect(getDemoTrackingFor(3, 0).pistas).toHaveLength(1)
  })
})
