import { describe, expect, it } from 'vitest'
import {
  PHOTO_FADE_MS,
  animationVariables,
  nextEntry,
  prefersReducedMotion,
} from './ficha.js'
import { CURSOR_BLINK_MS, SWEEP_MS } from './escritura.js'

describe('variables de la animación', () => {
  it('los tiempos pasan al CSS como variables', () => {
    expect(animationVariables()).toEqual({
      '--sweep-ms': `${SWEEP_MS}ms`,
      '--photo-fade-ms': `${PHOTO_FADE_MS}ms`,
      '--blink-ms': `${CURSOR_BLINK_MS}ms`,
    })
  })
})

describe('la animación no se repite con la misma ave', () => {
  const start = { code: null, key: 0, held: false, arriveAt: 0, sequenceId: null }

  it('al aparecer un ave la clave sube y la animación empieza', () => {
    const first = nextEntry(start, 'cisne')
    expect(first).toMatchObject({ code: 'cisne', key: 1, held: false })
  })

  it('si la ficha se actualiza con la misma ave, no cambia nada', () => {
    const first = nextEntry(start, 'cisne')
    expect(nextEntry(first, 'cisne')).toBe(first)
    expect(nextEntry(nextEntry(first, 'cisne'), 'cisne').key).toBe(1)
  })

  it('al cambiar a otra ave vuelve a animarse', () => {
    const first = nextEntry(start, 'cisne')
    expect(nextEntry(first, 'tagua').key).toBe(2)
  })

  it('al ocultarse la ficha la clave no cambia, para no cortar el fundido de salida', () => {
    const first = nextEntry(start, 'cisne')
    const hidden = nextEntry(first, null)
    expect(hidden).toMatchObject({ code: null, key: 1, held: false })
  })

  it('si la misma ave vuelve después de ocultarse, la ficha entra de nuevo', () => {
    const hidden = nextEntry(nextEntry(start, 'cisne'), null)
    expect(nextEntry(hidden, 'cisne').key).toBe(2)
  })
})

describe('la ficha espera el trazo solo cuando aparece por una confirmación', () => {
  const start = { code: null, key: 0, held: false, arriveAt: 0, sequenceId: null }
  const sequence = { id: 1, arriveAt: 5000 }

  it('si aparece con una secuencia, queda en espera hasta que llegue el trazo', () => {
    expect(nextEntry(start, 'cisne', sequence)).toMatchObject({ held: true, arriveAt: 5000, sequenceId: 1, key: 1 })
  })

  it('sin secuencia no espera nada', () => {
    expect(nextEntry(start, 'cisne', null).held).toBe(false)
    expect(nextEntry(start, 'cisne').held).toBe(false)
  })

  it('en el desfile la ficha que entra espera el trazo de su propia especie', () => {
    const showing = nextEntry(start, 'cisne', sequence)
    const paradeSequence = { id: 2, arriveAt: 9000, parade: true, code: 'tagua' }
    expect(nextEntry(showing, 'tagua', paradeSequence)).toMatchObject({ held: true, arriveAt: 9000, sequenceId: 2, key: 2 })
  })

  it('un trazo del desfile que apunta a otra especie no se usa', () => {
    const showing = nextEntry(start, 'cisne', sequence)
    const paradeSequence = { id: 2, arriveAt: 9000, parade: true, code: 'loica' }
    expect(nextEntry(showing, 'tagua', paradeSequence).held).toBe(false)
  })

  it('si la ficha rota a otra ave por el carrusel, no hay secuencia aunque siga vigente', () => {
    const showing = nextEntry(start, 'cisne', sequence)
    const rotated = nextEntry(showing, 'tagua', sequence)
    expect(rotated.held).toBe(false)
    expect(rotated.key).toBe(2)
  })

  it('una secuencia se usa una sola vez: si la ficha se oculta y vuelve, no se repite', () => {
    const showing = nextEntry(start, 'cisne', sequence)
    const hidden = nextEntry(showing, null, sequence)
    expect(hidden.sequenceId).toBe(1)
    expect(nextEntry(hidden, 'cisne', sequence).held).toBe(false)
  })

  it('otra confirmación posterior tiene otra secuencia y sí se usa', () => {
    const showing = nextEntry(start, 'cisne', sequence)
    const hidden = nextEntry(showing, null, sequence)
    const again = nextEntry(hidden, 'cisne', { id: 2, arriveAt: 9000 })
    expect(again).toMatchObject({ held: true, arriveAt: 9000, sequenceId: 2 })
  })

  it('si la ficha se oculta mientras espera, ya no espera', () => {
    const waiting = nextEntry(start, 'cisne', sequence)
    expect(nextEntry(waiting, null, sequence).held).toBe(false)
  })
})

describe('cámara lenta en la ficha', () => {
  it('los tiempos del barrido, la foto y el cursor se multiplican por el factor', () => {
    const slow = animationVariables(4)
    expect(slow['--sweep-ms']).toBe(`${SWEEP_MS * 4}ms`)
    expect(slow['--photo-fade-ms']).toBe(`${PHOTO_FADE_MS * 4}ms`)
    expect(slow['--blink-ms']).toBe(`${CURSOR_BLINK_MS * 4}ms`)
  })
})

describe('movimiento reducido', () => {
  it('detecta la preferencia del sistema', () => {
    expect(prefersReducedMotion({ matchMedia: () => ({ matches: true }) })).toBe(true)
    expect(prefersReducedMotion({ matchMedia: () => ({ matches: false }) })).toBe(false)
  })

  it('pregunta por la preferencia correcta', () => {
    let asked = null
    prefersReducedMotion({ matchMedia: (query) => { asked = query; return { matches: false } } })
    expect(asked).toBe('(prefers-reduced-motion: reduce)')
  })

  it('sin matchMedia o sin ventana no falla y deja animar', () => {
    expect(prefersReducedMotion({})).toBe(false)
    expect(prefersReducedMotion(null)).toBe(false)
  })
})

describe('panel sin aves', () => {
  it('muestra un mensaje tranquilo, sin la etiqueta de objetivo', async () => {
    const { EMPTY_TITLE, EMPTY_TEXT } = await import('./ficha.js')
    expect(EMPTY_TITLE).toBe('Observa el humedal')
    expect(EMPTY_TEXT.length).toBeGreaterThan(10)
    expect(`${EMPTY_TITLE} ${EMPTY_TEXT}`).not.toMatch(/objetivo/i)
  })
})

describe('mensaje sin aves mientras se confirma un ave', () => {
  it('sigue a la vista mientras la ficha recien confirmada espera el trazo', async () => {
    const { showsEmptyMessage } = await import('./ficha.js')
    expect(showsEmptyMessage({ visible: false })).toBe(true)
    expect(showsEmptyMessage({ visible: true, held: true })).toBe(true)
    expect(showsEmptyMessage({ visible: true, held: false })).toBe(false)
  })

  it('no aparece en el cambio de ave del desfile', async () => {
    const { showsEmptyMessage } = await import('./ficha.js')
    expect(showsEmptyMessage({ visible: true, held: true, swap: true })).toBe(false)
  })
})
