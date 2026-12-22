import { readFileSync } from 'node:fs'
import { describe, expect, it } from 'vitest'
import {
  BOX_COLOR,
  BOX_EDGE_OPACITY,
  BOX_EDGE_PX,
  BOX_DELAY_SECONDS,
  BOX_MARGIN_MIN_PX,
  BOX_MARGIN_RATIO,
  BOX_RADIUS_MAX_PX,
  BOX_RADIUS_MIN_PX,
  BOX_RADIUS_RATIO,
  BOX_STROKE_PX,
  BOX_UNDER_OPACITY,
  BOX_UNDER_STROKE_PX,
  CLOSE_MS,
  CONFIRMED_COLOR,
  FADE_IN_MS,
  FADE_MS,
  MAX_FRAME_DT_MS,
  SCREEN_EDGE_INSET_PX,
  SMOOTHING_MS,
  STALE_MS,
  applyTrackingMessage,
  boxFrame,
  boxRect,
  closeProgress,
  cornerRadius,
  containTransform,
  fadeInOpacity,
  fadeOpacity,
  fitRect,
  boxGlowColor,
  mixColor,
  paddedRect,
  projectBox,
  pruneSmoothing,
  rectCenter,
  toWindowRect,
  rectEdgePoint,
  roundedRectDistance,
  settleTracks,
  smoothBox,
  trackAge,
  isBoxShown,
  visibleFrames,
} from './recuadro.js'
import { DEMO_SPECIES, getDemoTracking } from './demoData.js'
import { createCarouselState, getSelectedBird, selectNextBird, updateBirdList } from './carousel.js'

const VIDEO = { ancho: 1280, alto: 720 }
const SCREEN = { width: 1920, height: 1080 }

function track(overrides = {}) {
  return { id: 1, estado: 'analizando', edad: 0, visible: true, bbox: [600, 300, 800, 420], ...overrides }
}

function message(pistas) {
  return { secuencia: 1, ...VIDEO, pistas }
}

describe('ajustes del recuadro', () => {
  it('trazo fino de 3 px con contorno oscuro de 7 px a 0,4 de opacidad', () => {
    expect(BOX_STROKE_PX).toBe(3)
    expect(BOX_UNDER_STROKE_PX).toBe(7)
    expect(BOX_UNDER_OPACITY).toBe(0.4)
    // borde oscuro de 1 px a cada lado del trazo, para que el turquesa se lea sobre cielos claros
    expect(BOX_EDGE_PX).toBe(1)
    expect(BOX_EDGE_OPACITY).toBeGreaterThanOrEqual(0.8)
    expect(BOX_STROKE_PX + 2 * BOX_EDGE_PX).toBeLessThan(BOX_UNDER_STROKE_PX)
  })

  it('suavizado de unos 90 ms con tiempo entre cuadros acotado a 100 ms', () => {
    expect(SMOOTHING_MS).toBe(90)
    expect(MAX_FRAME_DT_MS).toBe(100)
  })
})

describe('margen del recuadro', () => {
  it('es el 6% del lado mayor, igual en los 4 lados', () => {
    expect(BOX_MARGIN_RATIO).toBe(0.06)
    const rect = paddedRect({ cx: 500, cy: 400, width: 400, height: 200 })
    const margin = 0.06 * 400
    expect(rect.width).toBeCloseTo(400 + 2 * margin)
    expect(rect.height).toBeCloseTo(200 + 2 * margin)
    expect(rect.x).toBeCloseTo(500 - 200 - margin)
    expect(rect.y).toBeCloseTo(400 - 100 - margin)
  })

  it('un ave chica no baja del margen mínimo de 8 px', () => {
    expect(BOX_MARGIN_MIN_PX).toBe(8)
    const rect = paddedRect({ cx: 100, cy: 100, width: 50, height: 40 })
    expect(rect.width).toBeCloseTo(50 + 16)
    expect(rect.height).toBeCloseTo(40 + 16)
  })

  it('el margen crece con el tamaño del ave pasado el punto en que supera el mínimo', () => {
    const small = paddedRect({ cx: 0, cy: 0, width: 100, height: 100 })
    const large = paddedRect({ cx: 0, cy: 0, width: 600, height: 600 })
    expect((large.width - 600) / 2).toBeGreaterThan((small.width - 100) / 2)
  })
})

describe('esquinas redondeadas', () => {
  it('el radio es el 20% del lado menor', () => {
    expect(BOX_RADIUS_RATIO).toBe(0.2)
    expect(cornerRadius(300, 150)).toBeCloseTo(30)
    expect(cornerRadius(400, 120)).toBeCloseTo(24)
    expect(cornerRadius(120, 400)).toBeCloseTo(24)
  })

  it('nunca baja de 10 px ni pasa de 30 px', () => {
    expect(BOX_RADIUS_MIN_PX).toBe(10)
    expect(BOX_RADIUS_MAX_PX).toBe(30)
    expect(cornerRadius(100, 60)).toBe(12)
    expect(cornerRadius(100, 40)).toBe(10)
    expect(cornerRadius(2000, 1500)).toBe(30)
  })

  it('nunca pasa de la mitad del lado menor, ni en un rectángulo muy chico', () => {
    expect(cornerRadius(16, 16)).toBe(8)
    expect(cornerRadius(12, 400)).toBe(6)
    for (const [w, h] of [[8, 8], [14, 90], [200, 18], [30, 30]]) {
      expect(cornerRadius(w, h)).toBeLessThanOrEqual(Math.min(w, h) / 2)
    }
  })

  it('el rectángulo que se dibuja trae el radio de su tamaño final', () => {
    const rect = boxRect({ cx: 960, cy: 540, width: 400, height: 200 }, SCREEN)
    expect(rect.radius).toBeCloseTo(cornerRadius(rect.width, rect.height))
  })
})

describe('rectángulo dentro de la pantalla', () => {
  it('un ave en el centro no se toca', () => {
    const rect = boxRect({ cx: 960, cy: 540, width: 300, height: 200 }, SCREEN)
    const padded = paddedRect({ cx: 960, cy: 540, width: 300, height: 200 })
    expect(rect.x).toBeCloseTo(padded.x)
    expect(rect.width).toBeCloseTo(padded.width)
  })

  it('un ave pegada al borde izquierdo deja el recuadro dentro, con el trazo completo', () => {
    const rect = boxRect({ cx: 20, cy: 540, width: 200, height: 200 }, SCREEN)
    expect(rect.x).toBe(SCREEN_EDGE_INSET_PX)
    expect(rect.width).toBeGreaterThan(1)
  })

  it('en cada borde el recuadro queda a la distancia mínima de la pantalla', () => {
    const cases = [
      { cx: 5, cy: 540 },
      { cx: 1915, cy: 540 },
      { cx: 960, cy: 5 },
      { cx: 960, cy: 1075 },
    ]
    for (const place of cases) {
      const rect = boxRect({ ...place, width: 240, height: 160 }, SCREEN)
      expect(rect.x).toBeGreaterThanOrEqual(SCREEN_EDGE_INSET_PX)
      expect(rect.y).toBeGreaterThanOrEqual(SCREEN_EDGE_INSET_PX)
      expect(rect.x + rect.width).toBeLessThanOrEqual(SCREEN.width - SCREEN_EDGE_INSET_PX)
      expect(rect.y + rect.height).toBeLessThanOrEqual(SCREEN.height - SCREEN_EDGE_INSET_PX)
    }
  })

  it('un ave totalmente fuera de la pantalla no dibuja nada', () => {
    expect(boxRect({ cx: -500, cy: 540, width: 100, height: 100 }, SCREEN)).toBeNull()
    expect(fitRect({ x: 3000, y: 10, width: 50, height: 50 }, SCREEN)).toBeNull()
  })

  it('un ave que sale solo en parte queda recortada contra el borde', () => {
    const rect = fitRect({ x: -100, y: 100, width: 300, height: 200 }, SCREEN)
    expect(rect.x).toBe(SCREEN_EDGE_INSET_PX)
    expect(rect.x + rect.width).toBeCloseTo(200)
  })
})

describe('suavizado de la posición y el tamaño', () => {
  const from = { cx: 0, cy: 0, width: 100, height: 50 }
  const to = { cx: 100, cy: 200, width: 300, height: 150 }

  it('la primera vez aparece directo en su lugar', () => {
    expect(smoothBox(null, to, 16)).toEqual(to)
    expect(smoothBox(undefined, to, 16)).toEqual(to)
  })

  it('en un cuadro recorre la fracción 1 - e^(-dt/90 ms) de lo que falta', () => {
    const alpha = 1 - Math.exp(-16 / SMOOTHING_MS)
    const box = smoothBox(from, to, 16)
    expect(box.cx).toBeCloseTo(100 * alpha)
    expect(box.cy).toBeCloseTo(200 * alpha)
    expect(box.width).toBeCloseTo(100 + 200 * alpha)
    expect(box.height).toBeCloseTo(50 + 100 * alpha)
  })

  it('a los 90 ms recorre el 63% del camino', () => {
    expect(smoothBox(from, to, 90).cx).toBeCloseTo(100 * (1 - Math.exp(-1)))
  })

  it('nunca pasa del objetivo ni retrocede, aunque el cuadro tarde mucho', () => {
    let box = from
    let previous = 0
    for (let i = 0; i < 60; i += 1) {
      box = smoothBox(box, to, 16)
      expect(box.cx).toBeGreaterThanOrEqual(previous)
      expect(box.cx).toBeLessThanOrEqual(to.cx)
      previous = box.cx
    }
    expect(box.cx).toBeCloseTo(to.cx, 1)
    expect(smoothBox(from, to, 10000).cx).toBeLessThan(to.cx)
  })

  it('el tiempo entre cuadros se acota a 100 ms: un cuadro de 5 s no da un salto mayor que uno de 100 ms', () => {
    expect(smoothBox(from, to, 5000)).toEqual(smoothBox(from, to, MAX_FRAME_DT_MS))
  })

  it('un tiempo negativo o cero no mueve nada', () => {
    expect(smoothBox(from, to, 0)).toEqual(from)
    expect(smoothBox(from, to, -30)).toEqual(from)
  })

  it('llegar en pasos cortos o largos da casi lo mismo (no depende de la cadencia de cuadros)', () => {
    let fine = from
    for (let i = 0; i < 12; i += 1) {
      fine = smoothBox(fine, to, 10)
    }
    const coarse = smoothBox(from, to, 120 - 20)
    // 12 pasos de 10 ms equivalen a 120 ms, pero un paso grande se acota a 100 ms
    const expected = 100 * (1 - Math.exp(-120 / SMOOTHING_MS))
    expect(fine.cx).toBeCloseTo(expected, 5)
    expect(coarse.cx).toBeLessThanOrEqual(fine.cx + 1e-9)
  })

  it('sigue al ave: si el objetivo se mueve, la caja se acerca poco a poco', () => {
    let box = { cx: 100, cy: 100, width: 80, height: 60 }
    const target = { cx: 400, cy: 100, width: 80, height: 60 }
    box = smoothBox(box, target, 33)
    expect(box.cx).toBeGreaterThan(100)
    expect(box.cx).toBeLessThan(400)
  })
})

describe('estado del suavizado', () => {
  it('se limpia el de las pistas que ya no existen y se conserva el resto', () => {
    const state = { 1: { box: 'a' }, 2: { box: 'b' }, 3: { box: 'c' } }
    const next = pruneSmoothing(state, { 2: {}, 3: {} })
    expect(Object.keys(next).sort()).toEqual(['2', '3'])
    expect(next[2]).toBe(state[2])
  })

  it('sin pistas queda vacío y no cambia el original', () => {
    const state = { 1: { box: 'a' } }
    expect(pruneSmoothing(state, {})).toEqual({})
    expect(Object.keys(state)).toEqual(['1'])
  })
})

describe('borde del rectángulo redondeado', () => {
  const rect = { x: 100, y: 100, width: 200, height: 100 }
  const radius = 20

  it('la distancia es negativa dentro, cero en el borde y positiva fuera', () => {
    expect(roundedRectDistance(rect, radius, { x: 200, y: 150 })).toBeLessThan(0)
    expect(roundedRectDistance(rect, radius, { x: 300, y: 150 })).toBeCloseTo(0)
    expect(roundedRectDistance(rect, radius, { x: 350, y: 150 })).toBeCloseTo(50)
  })

  it('en la esquina el borde redondeado queda por dentro de la esquina recta', () => {
    expect(roundedRectDistance(rect, radius, { x: 300, y: 100 })).toBeGreaterThan(0)
  })

  it('el punto de salida hacia un ancla a la derecha está en el borde derecho', () => {
    const point = rectEdgePoint(rect, radius, { x: 900, y: 150 })
    expect(point.x).toBeCloseTo(300, 1)
    expect(point.y).toBeCloseTo(150, 1)
  })

  it('hacia arriba, abajo e izquierda sale por el borde que corresponde', () => {
    const up = rectEdgePoint(rect, radius, { x: 200, y: -500 })
    expect(up.y).toBeCloseTo(100, 1)
    expect(up.x).toBeCloseTo(200, 1)
    const down = rectEdgePoint(rect, radius, { x: 200, y: 900 })
    expect(down.y).toBeCloseTo(200, 1)
    const left = rectEdgePoint(rect, radius, { x: -400, y: 150 })
    expect(left.x).toBeCloseTo(100, 1)
  })

  it('el punto de salida está sobre la recta del centro al ancla y sobre el borde', () => {
    const toward = { x: 700, y: 480 }
    const center = rectCenter(rect)
    const point = rectEdgePoint(rect, radius, toward)
    expect(Math.abs(roundedRectDistance(rect, radius, point))).toBeLessThan(0.01)
    const cross = (point.x - center.x) * (toward.y - center.y) - (point.y - center.y) * (toward.x - center.x)
    expect(Math.abs(cross)).toBeLessThan(1)
  })

  it('en diagonal cruza el borde redondeado, no la esquina recta', () => {
    const point = rectEdgePoint(rect, radius, { x: 1000, y: 1000 })
    const sharpCorner = { x: 300, y: 200 }
    expect(Math.hypot(point.x - sharpCorner.x, point.y - sharpCorner.y)).toBeGreaterThan(3)
    expect(Math.abs(roundedRectDistance(rect, radius, point))).toBeLessThan(0.01)
  })

  it('si el ancla queda dentro del rectángulo, el trazo no se pasa de ahí', () => {
    const inside = { x: 250, y: 140 }
    expect(rectEdgePoint(rect, radius, inside)).toEqual(inside)
    const center = rectCenter(rect)
    expect(rectEdgePoint(rect, radius, center)).toEqual(center)
  })

  it('un ancla justo en el borde sale desde ese mismo punto', () => {
    const point = rectEdgePoint(rect, radius, { x: 300, y: 150 })
    expect(point.x).toBeCloseTo(300, 1)
    expect(point.y).toBeCloseTo(150, 1)
  })

  it('el centro del rectángulo es el punto medio', () => {
    expect(rectCenter(rect)).toEqual({ x: 200, y: 150 })
  })
})

describe('avance del cierre', () => {
  it('es 0 sin confirmar y llega a 1 en el tiempo de cierre', () => {
    expect(closeProgress(null, 1000)).toBe(0)
    expect(closeProgress(1000, 1000)).toBe(0)
    expect(closeProgress(1000, 1000 + CLOSE_MS / 2)).toBeCloseTo(0.5)
    expect(closeProgress(1000, 1000 + CLOSE_MS * 4)).toBe(1)
  })
})

describe('video completo con object-fit: contain, en su columna', () => {
  it('con la misma proporción el video llena el área', () => {
    const transform = containTransform(VIDEO, SCREEN)
    expect(transform.scale).toBeCloseTo(1.5)
    expect(transform.offsetX).toBeCloseTo(0)
    expect(transform.offsetY).toBeCloseTo(0)
  })

  it('en un área más alta quedan franjas arriba y abajo, nunca se recorta', () => {
    const tall = { width: 1000, height: 1000 }
    const transform = containTransform(VIDEO, tall)
    expect(transform.scale).toBeCloseTo(1000 / 1280)
    expect(transform.offsetX).toBeCloseTo(0)
    expect(transform.offsetY).toBeGreaterThan(0)
  })

  it('en un área más ancha quedan franjas a los lados', () => {
    const wide = { width: 2000, height: 800 }
    const transform = containTransform(VIDEO, wide)
    expect(transform.scale).toBeCloseTo(800 / 720)
    expect(transform.offsetX).toBeGreaterThan(0)
    expect(transform.offsetY).toBeCloseTo(0)
  })

  it('el centro del cuadro cae en el centro del área en cualquier proporción', () => {
    for (const viewport of [SCREEN, { width: 1000, height: 1000 }, { width: 2000, height: 800 }]) {
      const box = projectBox([620, 340, 660, 380], VIDEO, viewport)
      expect(box.cx).toBeCloseTo(viewport.width / 2)
      expect(box.cy).toBeCloseTo(viewport.height / 2)
    }
  })

  it('el tamaño del recuadro se escala igual que el video', () => {
    const tall = { width: 1000, height: 1000 }
    const box = projectBox([100, 100, 300, 200], VIDEO, tall)
    const { scale } = containTransform(VIDEO, tall)
    expect(box.width).toBeCloseTo(200 * scale)
    expect(box.height).toBeCloseTo(100 * scale)
  })

  // columna del video en los dos paneles, la pantalla menos cerca del 27% para la ficha
  const AREAS = {
    '1920x1080': { width: 1920 - 1920 * 0.27, height: 1080 },
    '1366x768': { width: 1366 - 1366 * 0.27, height: 768 },
  }

  for (const [name, area] of Object.entries(AREAS)) {
    it(`en ${name} un ave en cualquier esquina del cuadro queda dentro del área del video`, () => {
      for (const bbox of [[0, 0, 40, 40], [1240, 0, 1280, 40], [0, 680, 40, 720], [1240, 680, 1280, 720]]) {
        const box = projectBox(bbox, VIDEO, area)
        expect(box.cx - box.width / 2).toBeGreaterThanOrEqual(-1e-6)
        expect(box.cx + box.width / 2).toBeLessThanOrEqual(area.width + 1e-6)
        expect(box.cy - box.height / 2).toBeGreaterThanOrEqual(-1e-6)
        expect(box.cy + box.height / 2).toBeLessThanOrEqual(area.height + 1e-6)
      }
    })

    it(`en ${name} el video usa todo el ancho de su columna y deja franjas iguales arriba y abajo`, () => {
      const { scale, offsetX, offsetY } = containTransform(VIDEO, area)
      expect(VIDEO.ancho * scale).toBeCloseTo(area.width)
      expect(offsetX).toBeCloseTo(0)
      expect(offsetY).toBeCloseTo((area.height - VIDEO.alto * scale) / 2)
      expect(offsetY).toBeGreaterThan(0)
    })
  }
})

describe('del área del video a la ventana', () => {
  it('con margen y borde el recuadro se corre lo que se corre el área y conserva su tamaño', () => {
    const rect = { x: 100, y: 50, width: 80, height: 60, radius: 12 }
    expect(toWindowRect(rect, { x: 19, y: 19 })).toEqual({ x: 119, y: 69, width: 80, height: 60, radius: 12 })
    expect(toWindowRect(rect, { x: 0, y: 0 })).toEqual(rect)
  })

  it('el centro del ave en la ventana es el del área más el origen del área', () => {
    const area = { width: 1200, height: 1020 }
    const box = projectBox([620, 340, 660, 380], VIDEO, area)
    const rect = toWindowRect({ x: box.cx - box.width / 2, y: box.cy - box.height / 2, width: box.width, height: box.height }, { x: 19, y: 19 })
    expect(rectCenter(rect).x).toBeCloseTo(area.width / 2 + 19)
    expect(rectCenter(rect).y).toBeCloseTo(area.height / 2 + 19)
  })
})

describe('estilos de los dos paneles', () => {
  const css = readFileSync(new URL('./index.css', import.meta.url), 'utf8')

  it('el video se ve completo y la ficha va en su propia columna, sin cambiar de lado', () => {
    expect(css).toMatch(/\.video-layer\s*\{[^}]*object-fit:\s*contain/)
    expect(css).toMatch(/\.screen\s*\{[^}]*grid-template-columns:\s*minmax\(0,\s*1fr\)\s*var\(--panel-width\)/)
    expect(css).not.toMatch(/is-left|is-switching/)
  })

  it('hay margen alrededor y espacio entre los paneles, que crecen con la pantalla', () => {
    expect(css).toMatch(/--screen-margin:\s*clamp\([^)]*vh[^)]*\)/)
    expect(css).toMatch(/--panel-gap:\s*clamp\([^)]*vh[^)]*\)/)
    expect(css).toMatch(/\.screen\s*\{[^}]*padding:\s*var\(--screen-margin\)/)
    expect(css).toMatch(/\.screen\s*\{[^}]*gap:\s*var\(--panel-gap\)/)
  })

  it('el video es una tarjeta con borde y fondo negro, y la ficha un panel claro con el borde turquesa del recuadro', () => {
    expect(css).toMatch(/\.video-area\s*\{[^}]*background-color:\s*#000000[^}]*border:\s*var\(--card-border\)/)
    expect(css).toMatch(/\.side-panel\s*\{[^}]*border:\s*max\(3px,\s*0\.35vh\)\s*solid\s*var\(--accent\)/)
    // el marco de la foto usa el mismo turquesa del recuadro del video
    expect(css).toMatch(/\.kid-frame\s*\{[^}]*border:\s*max\(5px,\s*0\.6vh\)\s*solid\s*var\(--accent\)/)
  })

  it('el mensaje sin aves espera a que se vaya la ficha y se oculta al instante, nunca se superponen', () => {
    expect(css).toMatch(/\.panel-empty\.is-visible\s*\{[^}]*transition-delay:\s*300ms/)
    expect(css).toMatch(/\.panel-empty\.is-hidden\s*\{[^}]*transition-duration:\s*0ms/)
    expect(css).toMatch(/\.bird-panel\s*\{[^}]*transition:\s*opacity 300ms/)
  })

  it('la línea entre los paneles mide al menos 3 px y usa el turquesa de acento', () => {
    expect(css).toMatch(/--separator-width:\s*max\(3px,\s*0\.37vh\)/)
    expect(css).toMatch(/--accent:\s*#00b6dd/)
    expect(css).toMatch(/\.screen::after\s*\{[^}]*width:\s*var\(--separator-width\)[^}]*background-color:\s*var\(--accent\)/)
    // el ancho que resulta del valor del css en las dos pantallas de prueba, 1366x768 y 1920x1080
    const [, minPx, vh] = css.match(/--separator-width:\s*max\((\d+(?:\.\d+)?)px,\s*(\d+(?:\.\d+)?)vh\)/)
    const widthAt = (height) => Math.max(Number(minPx), (Number(vh) * height) / 100)
    expect(widthAt(768)).toBe(3)
    expect(widthAt(1080)).toBeCloseTo(4, 1)
  })

  it('el nombre común es el texto más grande y crece con la pantalla', () => {
    const size = (selector) => css.match(new RegExp(`\\${selector}\\s*\\{[^}]*font-size:\\s*clamp\\(([^)]*)\\)`))[1]
    const vh = (selector) => parseFloat(size(selector).split(',')[1])
    expect(vh('.kid-name')).toBeGreaterThan(vh('.kid-sci'))
    expect(vh('.kid-name')).toBeGreaterThan(vh('.kid-fact p'))
    expect(vh('.kid-name')).toBeGreaterThan(vh('.kid-fun p'))
    // en 1366x768 el nombre queda sobre 34 px y los datos sobre 19 px, en 1920x1080 los datos sobre 27 px
    expect(vh('.kid-name') * 7.68).toBeGreaterThan(34)
    expect(vh('.kid-fact p') * 7.68).toBeGreaterThan(19)
    expect(vh('.kid-fact p') * 10.8).toBeGreaterThanOrEqual(27)
  })

  it('la ficha mide cerca del 27% del ancho, unos 520 px en 1080p y unos 370 px en 768p', () => {
    const width = css.match(/--panel-width:\s*clamp\(([\d.]+)rem,\s*([\d.]+)vw,\s*([\d.]+)rem\)/)
    const [min, vw, max] = width.slice(1).map(Number)
    const panel = (screen) => Math.min(Math.max(min * 16, (vw / 100) * screen), max * 16)
    expect(vw).toBe(27)
    expect(Math.round(panel(1920))).toBe(518)
    expect(Math.round(panel(1366))).toBe(369)
  })
})

describe('desvanecimiento y color', () => {
  it('baja de 1 a 0 en 300 ms', () => {
    expect(FADE_MS).toBe(300)
    expect(fadeOpacity(0)).toBe(1)
    expect(fadeOpacity(150)).toBeCloseTo(0.5)
    expect(fadeOpacity(300)).toBe(0)
    expect(fadeOpacity(900)).toBe(0)
    expect(fadeOpacity(-50)).toBe(1)
  })

  it('el color pasa de blanco al turquesa de la ficha', () => {
    expect(mixColor([255, 255, 255], [0, 182, 221], 0)).toBe('rgb(255, 255, 255)')
    expect(mixColor([255, 255, 255], [0, 182, 221], 1)).toBe('rgb(0, 182, 221)')
    expect(mixColor([255, 255, 255], [0, 182, 221], 0.5)).toBe('rgb(128, 219, 238)')
  })

  it('el recuadro usa exactamente el turquesa de los acentos de la ficha y su brillo sale del mismo color', () => {
    const css = readFileSync(new URL('./index.css', import.meta.url), 'utf8')
    const accent = css.match(/--accent:\s*(#[0-9a-fA-F]{6})/)[1]
    expect(BOX_COLOR).toBe(accent)
    expect(BOX_COLOR).toBe('#00b6dd')
    expect(CONFIRMED_COLOR).toEqual([0, 182, 221])
    expect(boxGlowColor(0.9)).toBe('rgba(0, 182, 221, 0.9)')
  })

  it('ya no queda amarillo en el recuadro, su destello ni el trazo', () => {
    for (const file of ['./recuadro.js', './TrackingBox.jsx', './ConfirmationEffects.jsx', './index.css']) {
      const source = readFileSync(new URL(file, import.meta.url), 'utf8')
      expect(source, file).not.toMatch(/255,\s*235,\s*59|#ffeb3b/i)
    }
  })
})

describe('estado de las pistas', () => {
  it('una pista nueva queda analizando, sin confirmar y sin desvanecer', () => {
    const { tracks, newlyConfirmed } = applyTrackingMessage({}, message([track({ edad: 0.1 })]), 1000)
    expect(newlyConfirmed).toEqual([])
    expect(tracks[1]).toMatchObject({ state: 'analizando', ageAtReceive: 0.1, receivedAt: 1000, confirmedAt: null, fadingSince: null })
  })

  it('guarda la especie de la pista cuando viene y nada cuando no', () => {
    const analyzing = applyTrackingMessage({}, message([track({ edad: 0.5 })]), 1000)
    expect(analyzing.tracks[1].clase).toBeNull()
    const confirmed = applyTrackingMessage(analyzing.tracks, message([track({ estado: 'confirmada', edad: 2, clase: 'loica' })]), 1100)
    expect(confirmed.tracks[1].clase).toBe('loica')
  })

  it('al confirmarse avisa una sola vez y marca el momento', () => {
    const first = applyTrackingMessage({}, message([track({ edad: 1.9 })]), 1000)
    const confirmed = applyTrackingMessage(first.tracks, message([track({ estado: 'confirmada', edad: 2.0 })]), 1100)
    expect(confirmed.newlyConfirmed).toEqual([1])
    expect(confirmed.tracks[1].confirmedAt).toBe(1100)
    const again = applyTrackingMessage(confirmed.tracks, message([track({ estado: 'confirmada', edad: 2.1 })]), 1200)
    expect(again.newlyConfirmed).toEqual([])
    expect(again.tracks[1].confirmedAt).toBe(1100)
  })

  it('una pista que ya llega confirmada aparece cerrada, sin animación', () => {
    const { tracks } = applyTrackingMessage({}, message([track({ estado: 'confirmada', edad: 7 })]), 5000)
    expect(closeProgress(tracks[1].confirmedAt, 5000)).toBe(1)
  })

  it('una pista que ya no viene en el mensaje empieza a desvanecerse donde quedó', () => {
    const first = applyTrackingMessage({}, message([track({ edad: 1.0 })]), 1000)
    const gone = applyTrackingMessage(first.tracks, message([]), 1200)
    expect(gone.tracks[1].fadingSince).toBe(1200)
    expect(gone.tracks[1].bbox).toEqual([600, 300, 800, 420])
    const later = applyTrackingMessage(gone.tracks, message([]), 1300)
    expect(later.tracks[1].fadingSince).toBe(1200)
  })

  it('una pista confirmada que se pierde se desvanece', () => {
    const first = applyTrackingMessage({}, message([track({ estado: 'confirmada', edad: 3 })]), 1000)
    const losing = applyTrackingMessage(first.tracks, message([track({ estado: 'perdiendo', edad: 3.2, visible: false })]), 1200)
    expect(losing.tracks[1].fadingSince).toBe(1200)
  })

  it('la pista terminada de desvanecer se quita y antes no', () => {
    const first = applyTrackingMessage({}, message([track()]), 1000)
    const gone = applyTrackingMessage(first.tracks, message([]), 1100)
    expect(Object.keys(settleTracks(gone.tracks, 1100 + FADE_MS - 1))).toEqual(['1'])
    expect(settleTracks(gone.tracks, 1100 + FADE_MS)).toEqual({})
  })

  it('sin mensajes por más del tiempo de espera, la pista se desvanece', () => {
    const first = applyTrackingMessage({}, message([track()]), 1000)
    const quiet = settleTracks(first.tracks, 1000 + STALE_MS)
    expect(quiet[1].fadingSince).toBeNull()
    const stale = settleTracks(first.tracks, 1000 + STALE_MS + 1)
    expect(stale[1].fadingSince).toBe(1000 + STALE_MS + 1)
  })

  it('la edad sigue avanzando entre mensajes y se detiene al desvanecerse', () => {
    const { tracks } = applyTrackingMessage({}, message([track({ edad: 0.5 })]), 1000)
    expect(trackAge(tracks[1], 1500)).toBeCloseTo(1.0)
    const gone = applyTrackingMessage(tracks, message([]), 1500).tracks
    expect(trackAge(gone[1], 3000)).toBeCloseTo(1.0)
  })
})

describe('cuadro de un recuadro', () => {
  function trackAt(edad, state = 'analizando', receivedAt = 0) {
    return applyTrackingMessage({}, message([track({ edad, estado: state })]), receivedAt).tracks[1]
  }
  function boxOf(item) {
    return projectBox(item.bbox, item.video, SCREEN)
  }
  function frameOf(item, now) {
    return boxFrame(item, boxOf(item), SCREEN, now)
  }

  it('rodea al ave con su margen, centrado en ella', () => {
    const item = trackAt(0.8)
    const frame = frameOf(item, 0)
    const box = boxOf(item)
    expect(rectCenter(frame.rect).x).toBeCloseTo(box.cx)
    expect(rectCenter(frame.rect).y).toBeCloseTo(box.cy)
    expect(frame.rect.width).toBeGreaterThan(box.width)
    expect(frame.rect.radius).toBeGreaterThanOrEqual(BOX_RADIUS_MIN_PX)
    expect(frame.opacity).toBe(1)
    expect(frame.color).toBe('rgb(255, 255, 255)')
    expect(frame.closed).toBe(false)
  })

  it('no se dibuja nada hasta que la pista lleva el tiempo de retraso', () => {
    expect(BOX_DELAY_SECONDS).toBe(0.4)
    expect(frameOf(trackAt(0), 0)).toBeNull()
    expect(frameOf(trackAt(0.2), 0)).toBeNull()
    expect(frameOf(trackAt(BOX_DELAY_SECONDS), 0)).toBeNull()
    expect(frameOf(trackAt(BOX_DELAY_SECONDS + 0.01), 0)).not.toBeNull()
  })

  it('aparece con un fundido de entrada corto de 150 ms', () => {
    expect(FADE_IN_MS).toBe(150)
    expect(fadeInOpacity(BOX_DELAY_SECONDS)).toBe(0)
    expect(fadeInOpacity(BOX_DELAY_SECONDS + FADE_IN_MS / 2000)).toBeCloseTo(0.5)
    expect(fadeInOpacity(BOX_DELAY_SECONDS + FADE_IN_MS / 1000)).toBe(1)
    expect(fadeInOpacity(5)).toBe(1)
    expect(frameOf(trackAt(0.475), 0).opacity).toBeCloseTo(0.5)
    expect(frameOf(trackAt(0.6), 0).opacity).toBe(1)
  })

  it('la edad avanza entre mensajes, así aparece aunque el mensaje traiga menos de 0,4 s', () => {
    const item = trackAt(0.2, 'analizando', 1000)
    expect(frameOf(item, 1000)).toBeNull()
    expect(frameOf(item, 1400).opacity).toBe(1)
  })

  it('una pista que muere antes del retraso nunca llega a dibujarse', () => {
    const born = applyTrackingMessage({}, message([track({ edad: 0.1 })]), 0).tracks
    const gone = applyTrackingMessage(born, message([]), 100).tracks
    expect(frameOf(gone[1], 100)).toBeNull()
    expect(frameOf(gone[1], 150)).toBeNull()
  })

  it('el fundido de salida y el de entrada se combinan: gana el más transparente', () => {
    const item = { ...trackAt(0.475), fadingSince: 0 }
    expect(frameOf(item, 150).opacity).toBeCloseTo(0.5)
    expect(frameOf({ ...item, fadingSince: 0 }, 225).opacity).toBeCloseTo(0.25)
  })

  it('un recuadro ya confirmado se ve completo y turquesa', () => {
    const frame = frameOf(trackAt(7, 'confirmada'), 0)
    expect(frame.opacity).toBe(1)
    expect(frame.closed).toBe(true)
    expect(frame.color).toBe('rgb(0, 182, 221)')
  })

  it('al confirmarse pasa de blanco a turquesa en 250 ms', () => {
    const first = applyTrackingMessage({}, message([track({ edad: 1.9 })]), 0).tracks
    const confirmed = applyTrackingMessage(first, message([track({ estado: 'confirmada', edad: 2 })]), 100).tracks[1]
    const during = frameOf(confirmed, 100 + CLOSE_MS / 2)
    expect(during.closed).toBe(false)
    expect(during.color).not.toBe('rgb(255, 255, 255)')
    expect(during.color).not.toBe('rgb(0, 182, 221)')
    const done = frameOf(confirmed, 100 + CLOSE_MS)
    expect(done.closed).toBe(true)
    expect(done.color).toBe('rgb(0, 182, 221)')
  })

  it('se desvanece en 300 ms y después ya no se dibuja', () => {
    const item = { ...trackAt(1), fadingSince: 1000 }
    expect(frameOf(item, 1000).opacity).toBe(1)
    expect(frameOf(item, 1150).opacity).toBeCloseTo(0.5)
    expect(frameOf(item, 1000 + FADE_MS)).toBeNull()
  })

  it('un ave fuera de la pantalla no dibuja nada', () => {
    const item = trackAt(1)
    expect(boxFrame(item, { cx: -900, cy: 500, width: 100, height: 100 }, SCREEN, 0)).toBeNull()
  })
})

describe('modo demostración del seguimiento', () => {
  it('empieza analizando, se confirma a los 2 s y después se pierde', () => {
    expect(getDemoTracking(1).pistas[0].estado).toBe('analizando')
    expect(getDemoTracking(3).pistas[0].estado).toBe('confirmada')
    expect(getDemoTracking(6.2).pistas[0].estado).toBe('perdiendo')
    expect(getDemoTracking(8).pistas).toEqual([])
  })

  it('cada ciclo es una pista nueva con la edad desde cero', () => {
    const second = getDemoTracking(9.5).pistas[0]
    expect(second.id).toBe(2)
    expect(second.edad).toBeCloseTo(0.5)
  })

  it('tiene el mismo formato que el canal real', () => {
    const data = getDemoTracking(1)
    expect(data).toMatchObject({ ancho: 1280, alto: 720 })
    expect(data.pistas[0].bbox).toHaveLength(4)
  })
})

describe('recuadro solo sobre la especie de la ficha', () => {
  const CISNE = 'cisne_de_cuello_negro'
  const TAGUA = 'tagua_comun'

  // un ave con 3 s de vida, ya visible, confirmada con su especie salvo que siga analizando
  function bird(id, clase, x, estado = 'confirmada') {
    return track({ id, estado, edad: 3, clase: estado === 'analizando' ? null : clase, bbox: [x, 300, x + 100, 380] })
  }
  function framesAt(tracks, now) {
    return Object.values(tracks)
      .map((item) => boxFrame(item, projectBox(item.bbox, item.video, SCREEN), SCREEN, now))
      .filter(Boolean)
  }
  function drawnIds(tracks, selectedCode, now) {
    return visibleFrames(framesAt(tracks, now), selectedCode).map((frame) => frame.id).sort()
  }
  // la especie que muestra la ficha, igual que en App.jsx
  function shownCode(carousel) {
    const selected = getSelectedBird(carousel)
    return selected ? selected.codigo_clase : null
  }

  it('sin ficha se dibuja todo, también lo que se está analizando', () => {
    expect(isBoxShown(null, null)).toBe(true)
    expect(isBoxShown(CISNE, undefined)).toBe(true)
    const { tracks } = applyTrackingMessage({}, message([bird(1, CISNE, 100), bird(2, null, 500, 'analizando')]), 0)
    expect(drawnIds(tracks, null, 0)).toEqual([1, 2])
  })

  it('una especie: el recuadro queda igual que antes', () => {
    const { tracks } = applyTrackingMessage({}, message([bird(1, CISNE, 100)]), 0)
    const frames = framesAt(tracks, 0)
    expect(visibleFrames(frames, CISNE)).toEqual(frames)
    expect(drawnIds(tracks, CISNE, 0)).toEqual([1])
  })

  it('una especie con varios individuos: recuadro en todos', () => {
    const { tracks } = applyTrackingMessage({}, message([bird(1, CISNE, 100), bird(2, CISNE, 500)]), 0)
    expect(drawnIds(tracks, CISNE, 0)).toEqual([1, 2])
  })

  it('dos especies: solo se encuadra la de la ficha', () => {
    const pistas = [bird(1, CISNE, 100), bird(2, CISNE, 300), bird(3, TAGUA, 700)]
    const { tracks } = applyTrackingMessage({}, message(pistas), 0)
    expect(drawnIds(tracks, CISNE, 0)).toEqual([1, 2])
    expect(drawnIds(tracks, TAGUA, 0)).toEqual([3])
  })

  it('con ficha abierta no se dibuja un ave que todavía no tiene especie', () => {
    const { tracks } = applyTrackingMessage({}, message([bird(1, CISNE, 100), bird(2, null, 500, 'analizando')]), 0)
    expect(drawnIds(tracks, CISNE, 0)).toEqual([1])
  })

  it('cambio de objetivo: el recuadro pasa a la otra especie cuando rota el carrusel, sin saltos', () => {
    const { tracks } = applyTrackingMessage({}, message([bird(1, CISNE, 100), bird(3, TAGUA, 700)]), 0)
    let carousel = updateBirdList(createCarouselState(), [{ codigo_clase: CISNE }, { codigo_clase: TAGUA }])
    expect(drawnIds(tracks, shownCode(carousel), 0)).toEqual([1])
    const frames = framesAt(tracks, 0)
    carousel = selectNextBird(carousel)
    expect(shownCode(carousel)).toBe(TAGUA)
    const after = visibleFrames(frames, shownCode(carousel))
    expect(after.map((frame) => frame.id)).toEqual([3])
    // es el mismo recuadro que ya se calculaba, aparece en su lugar y no desde otro punto
    expect(after[0]).toEqual(frames.find((frame) => frame.id === 3))
    // y al volver, vuelve el cisne
    expect(drawnIds(tracks, shownCode(selectNextBird(carousel)), 0)).toEqual([1])
  })

  it('el ave de la ficha sale del cuadro: su recuadro se desvanece y no aparece otro hasta que cambia la ficha', () => {
    let tracks = applyTrackingMessage({}, message([bird(1, CISNE, 100), bird(3, TAGUA, 700)]), 0).tracks
    let carousel = updateBirdList(createCarouselState(), [{ codigo_clase: CISNE }, { codigo_clase: TAGUA }])
    // el cisne deja de venir en el canal
    tracks = applyTrackingMessage(tracks, message([bird(3, TAGUA, 700)]), 1000).tracks
    const fading = visibleFrames(framesAt(tracks, 1100), shownCode(carousel))
    expect(fading.map((frame) => frame.id)).toEqual([1])
    expect(fading[0].opacity).toBeLessThan(1)
    // terminado el desvanecimiento no queda ningun recuadro, la tagua no se encuadra mientras la ficha sea del cisne
    tracks = settleTracks(tracks, 1000 + FADE_MS)
    expect(drawnIds(tracks, shownCode(carousel), 1000 + FADE_MS)).toEqual([])
    // cuando el cisne sale de la lista, la ficha pasa a la tagua y su recuadro aparece
    carousel = updateBirdList(carousel, [{ codigo_clase: TAGUA }])
    expect(shownCode(carousel)).toBe(TAGUA)
    expect(drawnIds(tracks, shownCode(carousel), 1000 + FADE_MS)).toEqual([3])
  })

  it('en modo demostración la pista confirmada trae la especie, como el canal real', () => {
    expect(getDemoTracking(1).pistas[0].clase).toBeNull()
    expect(getDemoTracking(3).pistas[0].clase).toBe(DEMO_SPECIES[0].codigo_clase)
  })
})
