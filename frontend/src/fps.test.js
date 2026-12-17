import { readFileSync } from 'node:fs'
import { describe, expect, it } from 'vitest'
import { formatFps, initialFpsVisible, isFpsToggleKey } from './fps.js'

describe('contador de FPS', () => {
  it('muestra un decimal con coma', () => {
    expect(formatFps(27.43)).toBe('FPS 27,4')
    expect(formatFps(30)).toBe('FPS 30,0')
    expect(formatFps(118.96)).toBe('FPS 119,0')
  })

  it('sin dato o con cero muestra una raya', () => {
    expect(formatFps(null)).toBe('FPS --')
    expect(formatFps(undefined)).toBe('FPS --')
    expect(formatFps(0)).toBe('FPS --')
    expect(formatFps(Number.NaN)).toBe('FPS --')
  })

  it('es visible por defecto y ?fps=0 lo deja oculto desde el inicio', () => {
    expect(initialFpsVisible('')).toBe(true)
    expect(initialFpsVisible('?modo=x')).toBe(true)
    expect(initialFpsVisible('?fps=1')).toBe(true)
    expect(initialFpsVisible('?fps=0')).toBe(false)
    expect(initialFpsVisible('?otra=1&fps=0')).toBe(false)
  })

  it('solo la tecla f, sin modificadores, lo oculta o lo muestra', () => {
    expect(isFpsToggleKey({ key: 'f' })).toBe(true)
    expect(isFpsToggleKey({ key: 'F' })).toBe(true)
    expect(isFpsToggleKey({ key: 'g' })).toBe(false)
    expect(isFpsToggleKey({ key: 'f', ctrlKey: true })).toBe(false)
    expect(isFpsToggleKey({ key: 'f', repeat: true })).toBe(false)
  })

  it('va arriba a la derecha del video, por debajo de los recuadros y sin recibir clics', () => {
    const css = readFileSync(new URL('./index.css', import.meta.url), 'utf8')
    const rule = css.match(/\.fps-counter\s*\{([^}]*)\}/)[1]
    const boxRule = css.match(/\.box-layer\s*\{([^}]*)\}/)[1]
    expect(rule).toMatch(/position:\s*absolute/)
    expect(rule).toMatch(/top:/)
    expect(rule).toMatch(/right:/)
    expect(rule).toMatch(/pointer-events:\s*none/)
    const z = Number(rule.match(/z-index:\s*(\d+)/)[1])
    const boxZ = Number(boxRule.match(/z-index:\s*(\d+)/)[1])
    expect(z).toBeLessThan(boxZ)
    // letra legible a distancia, 2,6vh son unos 28 px en 1080p
    expect(rule).toMatch(/font-size:\s*clamp\([^)]*2\.6vh/)
  })

  it('el contador va dentro del area del video y lee el dato del servidor', () => {
    const app = readFileSync(new URL('./App.jsx', import.meta.url), 'utf8')
    const area = app.slice(app.indexOf('className="video-area"'), app.indexOf('<ConfirmationEffects'))
    expect(area).toContain('<FpsCounter fps={fps} />')
    expect(app).toContain('setFps(data.fps_informativo)')
  })
})
