import { afterEach, beforeEach, describe, expect, it, vi } from 'vitest'
import {
  createCarouselState,
  getSelectedBird,
  selectNextBird,
  startCarouselTimer,
  updateBirdList,
} from './carousel.js'
import { getDemoResponse } from './demoData.js'

const SWAN = {
  codigo_clase: 'cisne_de_cuello_negro',
  nombre_comun: 'Cisne de Cuello Negro',
  confianza: 0.91,
  miniatura: null,
}

const COOT = {
  codigo_clase: 'tagua_comun',
  nombre_comun: 'Tagua Común',
  confianza: 0.84,
  miniatura: null,
}

const LAPWING = {
  codigo_clase: 'queltehue',
  nombre_comun: 'Queltehue o Treile',
  confianza: 0.88,
  miniatura: null,
}

describe('carousel logic', () => {
  beforeEach(() => {
    vi.useFakeTimers()
  })

  afterEach(() => {
    vi.useRealTimers()
  })

  it('rotates to the next bird every N seconds and wraps around', () => {
    let state = updateBirdList(createCarouselState(), [SWAN, COOT, LAPWING])
    expect(getSelectedBird(state).codigo_clase).toBe('cisne_de_cuello_negro')

    const stop = startCarouselTimer(() => {
      state = selectNextBird(state)
    }, 15)

    vi.advanceTimersByTime(14_999)
    expect(getSelectedBird(state).codigo_clase).toBe('cisne_de_cuello_negro')

    vi.advanceTimersByTime(1)
    expect(getSelectedBird(state).codigo_clase).toBe('tagua_comun')

    vi.advanceTimersByTime(15_000)
    expect(getSelectedBird(state).codigo_clase).toBe('queltehue')

    vi.advanceTimersByTime(15_000)
    expect(getSelectedBird(state).codigo_clase).toBe('cisne_de_cuello_negro')

    stop()
  })

  it('keeps a single bird stable without closing or changing state reference on timer ticks', () => {
    let state = updateBirdList(createCarouselState(), [SWAN])

    const stop = startCarouselTimer(() => {
      const next = selectNextBird(state)
      expect(next).toBe(state)
      state = next
    }, 20)

    vi.advanceTimersByTime(60_000)
    expect(getSelectedBird(state).codigo_clase).toBe('cisne_de_cuello_negro')

    // Si llega una actualización de confianza de la misma ave, sigue abierta
    state = updateBirdList(state, [{ ...SWAN, confianza: 0.96 }])
    const selected = getSelectedBird(state)
    expect(selected.codigo_clase).toBe('cisne_de_cuello_negro')
    expect(selected.confianza).toBe(0.96)

    stop()
  })

  it('switches immediately without errors or null gaps when the current bird leaves the list', () => {
    let state = updateBirdList(createCarouselState(), [SWAN, COOT, LAPWING])
    state = selectNextBird(state)
    expect(getSelectedBird(state).codigo_clase).toBe('tagua_comun')

    // Sale tagua_comun y pasa de inmediato a la siguiente ave disponible
    state = updateBirdList(state, [SWAN, LAPWING])
    expect(getSelectedBird(state)).not.toBeNull()
    expect(getSelectedBird(state).codigo_clase).toBe('queltehue')

    // Sale queltehue y queda solo cisne_de_cuello_negro
    state = updateBirdList(state, [SWAN])
    expect(getSelectedBird(state).codigo_clase).toBe('cisne_de_cuello_negro')

    // Cuando ya no quedan aves, devuelve null para mostrar solo el video
    state = updateBirdList(state, [])
    expect(getSelectedBird(state)).toBeNull()
    expect(state.selectedCode).toBeNull()
  })

  it('rotates through all 6 demo species with null thumbnails', () => {
    const demo = getDemoResponse()
    expect(demo.aves).toHaveLength(6)
    expect(demo.aves.every((bird) => bird.miniatura === null)).toBe(true)

    let state = updateBirdList(createCarouselState(), demo.aves)
    const visited = [getSelectedBird(state).codigo_clase]

    const stop = startCarouselTimer(() => {
      state = selectNextBird(state)
      visited.push(getSelectedBird(state).codigo_clase)
    }, demo.rotation_seconds)

    vi.advanceTimersByTime(demo.rotation_seconds * 1000 * 5)
    expect(visited).toEqual([
      'cisne_de_cuello_negro',
      'tagua_comun',
      'queltehue',
      'loica',
      'martin_pescador',
      'chucao',
    ])

    stop()
  })
})
