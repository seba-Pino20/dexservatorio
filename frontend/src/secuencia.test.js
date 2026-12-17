import { describe, expect, it } from 'vitest'
import {
  ARRIVAL_FLASH_MS,
  COMET_LENGTH_FRACTION,
  CURVE_BEND,
  FLASH_EXPAND,
  FLASH_GLOW_PX,
  FLASH_MS,
  MAX_FICHA_DELAY_MS,
  TRAVEL_MS,
  TRAVEL_START_MS,
  anchorPoint,
  arrivalMs,
  bezierPoint,
  buildCurve,
  cometSegments,
  easeInOut,
  flashGlow,
  flashRect,
  pointAtFraction,
  sequencePhase,
  totalSequenceMs,
} from './secuencia.js'
import { cornerRadius, rectCenter, rectEdgePoint } from './recuadro.js'
import { readTimeScale } from './tiempo.js'

const PANEL = { left: 800, top: 24, width: 456, height: 672 }

function distance(a, b) {
  return Math.hypot(a.x - b.x, a.y - b.y)
}

describe('tiempos de la secuencia', () => {
  it('la ficha no se retrasa más de 500 ms por culpa de la secuencia', () => {
    expect(arrivalMs(1)).toBe(TRAVEL_START_MS + TRAVEL_MS)
    expect(arrivalMs(1)).toBeLessThanOrEqual(MAX_FICHA_DELAY_MS)
  })

  it('el destello dura unos 300 ms y el viaje unos 450 ms', () => {
    expect(FLASH_MS).toBe(300)
    expect(TRAVEL_MS).toBe(450)
  })

  it('las fases van en orden: destello, viaje, llegada', () => {
    expect(sequencePhase(0, 1).flash).toBe(0)
    expect(sequencePhase(0, 1).travel).toBeNull()
    expect(sequencePhase(TRAVEL_START_MS, 1).travel).toBe(0)
    expect(sequencePhase(200, 1).flash).not.toBeNull()
    expect(sequencePhase(200, 1).travel).not.toBeNull()
    expect(sequencePhase(FLASH_MS, 1).flash).toBeNull()
    expect(sequencePhase(arrivalMs(1) - 1, 1).arrived).toBe(false)
    expect(sequencePhase(arrivalMs(1), 1).arrived).toBe(true)
    expect(sequencePhase(arrivalMs(1), 1).arrival).toBe(0)
    expect(sequencePhase(arrivalMs(1), 1).travel).toBeNull()
  })

  it('el destello de llegada empieza justo cuando el trazo llega y la secuencia termina después', () => {
    expect(sequencePhase(arrivalMs(1) + ARRIVAL_FLASH_MS / 2, 1).arrival).toBeCloseTo(0.5)
    expect(sequencePhase(arrivalMs(1) + ARRIVAL_FLASH_MS - 1, 1).done).toBe(false)
    expect(sequencePhase(totalSequenceMs(1), 1).done).toBe(true)
    expect(totalSequenceMs(1)).toBe(arrivalMs(1) + ARRIVAL_FLASH_MS)
  })

  it('el avance del viaje sube de 0 a casi 1 sin bajar nunca', () => {
    let previous = -1
    for (let ms = TRAVEL_START_MS; ms < arrivalMs(1); ms += 10) {
      const travel = sequencePhase(ms, 1).travel
      expect(travel).toBeGreaterThanOrEqual(previous)
      previous = travel
    }
    expect(previous).toBeGreaterThan(0.95)
  })

  it('la aceleración es suave: arranca y frena despacio', () => {
    expect(easeInOut(0)).toBe(0)
    expect(easeInOut(1)).toBe(1)
    expect(easeInOut(0.5)).toBeCloseTo(0.5)
    expect(easeInOut(0.1)).toBeLessThan(0.1)
    expect(easeInOut(0.9)).toBeGreaterThan(0.9)
    expect(easeInOut(-1)).toBe(0)
    expect(easeInOut(2)).toBe(1)
  })

  it('el brillo del borde sube hasta su máximo a mitad del destello y vuelve a 0', () => {
    expect(flashGlow(0, 1)).toBeCloseTo(0)
    expect(flashGlow(FLASH_MS / 2, 1)).toBeCloseTo(FLASH_GLOW_PX)
    expect(flashGlow(FLASH_MS, 1)).toBeCloseTo(0)
    expect(flashGlow(FLASH_MS + 100, 1)).toBe(0)
    expect(flashGlow(-50, 1)).toBe(0)
  })

  it('el rectángulo del destello crece un 22% desde su centro y se desvanece', () => {
    const rect = { x: 100, y: 200, width: 300, height: 150 }
    expect(FLASH_EXPAND).toBe(0.22)
    const start = flashRect(0, rect)
    const end = flashRect(1, rect)
    expect(start.width).toBeCloseTo(300)
    expect(start.height).toBeCloseTo(150)
    expect(end.width).toBeCloseTo(300 * 1.22)
    expect(end.height).toBeCloseTo(150 * 1.22)
    expect(end.opacity).toBeCloseTo(0)
    expect(start.opacity).toBeGreaterThan(0.5)
    expect(rectCenter(end).x).toBeCloseTo(250)
    expect(rectCenter(end).y).toBeCloseTo(275)
    expect(end.radius).toBeCloseTo(cornerRadius(end.width, end.height))
  })

  it('el destello solo crece, nunca se achica a mitad de camino', () => {
    const rect = { x: 0, y: 0, width: 200, height: 100 }
    let previous = 0
    for (let p = 0; p <= 1; p += 0.1) {
      const width = flashRect(p, rect).width
      expect(width).toBeGreaterThanOrEqual(previous)
      previous = width
    }
  })
})

describe('cámara lenta', () => {
  it('con un factor, todos los tiempos de la secuencia se multiplican', () => {
    expect(arrivalMs(4)).toBe(arrivalMs(1) * 4)
    expect(totalSequenceMs(4)).toBe(totalSequenceMs(1) * 4)
    expect(sequencePhase(FLASH_MS * 4 - 1, 4).flash).not.toBeNull()
    expect(sequencePhase(FLASH_MS * 4, 4).flash).toBeNull()
    expect(sequencePhase(arrivalMs(4), 4).arrived).toBe(true)
    expect(sequencePhase(arrivalMs(4) - 1, 4).arrived).toBe(false)
  })

  it('el parámetro lento de la dirección se lee y se limita de 1 a 20', () => {
    expect(readTimeScale('?lento=4')).toBe(4)
    expect(readTimeScale('?otro=1&lento=2.5')).toBe(2.5)
    expect(readTimeScale('')).toBe(1)
    expect(readTimeScale('?lento=0.5')).toBe(1)
    expect(readTimeScale('?lento=100')).toBe(1)
    expect(readTimeScale('?lento=abc')).toBe(1)
    expect(readTimeScale(undefined)).toBe(1)
  })
})

describe('punto de llegada y salida del trazo', () => {
  it('en pantalla ancha llega al borde izquierdo de la ficha, a la altura del recuadro', () => {
    expect(anchorPoint(PANEL, { x: 300, y: 300 }, false)).toEqual({ x: PANEL.left, y: 300 })
  })

  it('con la ficha a la izquierda llega al borde derecho de la ficha, a la altura del recuadro', () => {
    const left = { left: 16, top: 16, width: 480, height: 688 }
    expect(anchorPoint(left, { x: 900, y: 300 }, false, 'left')).toEqual({ x: 496, y: 300 })
  })

  it('en telefono vertical el lado no cambia nada', () => {
    const sheet = { left: 8, top: 400, width: 374, height: 430 }
    expect(anchorPoint(sheet, { x: 150, y: 100 }, true, 'left')).toEqual(anchorPoint(sheet, { x: 150, y: 100 }, true))
  })

  it('el punto de llegada no pasa de las esquinas de la ficha', () => {
    expect(anchorPoint(PANEL, { x: 300, y: -500 }, false).y).toBeGreaterThan(PANEL.top)
    expect(anchorPoint(PANEL, { x: 300, y: 5000 }, false).y).toBeLessThan(PANEL.top + PANEL.height)
  })

  it('en teléfono vertical llega al borde superior de la ficha, al ancho del recuadro', () => {
    const sheet = { left: 8, top: 400, width: 374, height: 430 }
    expect(anchorPoint(sheet, { x: 150, y: 100 }, true)).toEqual({ x: 150, y: 400 })
    const far = anchorPoint(sheet, { x: 5000, y: 100 }, true)
    expect(far.y).toBe(400)
    expect(far.x).toBeLessThan(sheet.left + sheet.width)
  })

  it('el trazo sale del borde del recuadro, en la recta del centro hacia la ficha', () => {
    const rect = { x: 50, y: 50, width: 100, height: 100 }
    const start = rectEdgePoint(rect, 20, { x: 800, y: 100 })
    expect(start.x).toBeCloseTo(150, 1)
    expect(start.y).toBeCloseTo(100, 1)
  })

  it('si el punto de llegada queda dentro del recuadro, el trazo no se pasa de ahí', () => {
    const rect = { x: 0, y: 0, width: 400, height: 400 }
    const anchor = { x: 300, y: 200 }
    expect(rectEdgePoint(rect, 30, anchor)).toEqual(anchor)
  })

  it('con el punto de llegada igual al centro no falla', () => {
    const rect = { x: 0, y: 0, width: 100, height: 100 }
    const point = rectEdgePoint(rect, 10, { x: 50, y: 50 })
    expect(Number.isFinite(point.x) && Number.isFinite(point.y)).toBe(true)
  })
})

describe('curva de Bézier', () => {
  const p0 = { x: 200, y: 400 }
  const p3 = { x: 800, y: 300 }
  const curve = buildCurve(p0, p3)

  it('empieza y termina en los puntos dados', () => {
    expect(distance(pointAtFraction(curve, 0), p0)).toBeLessThan(0.001)
    expect(distance(pointAtFraction(curve, 1), p3)).toBeLessThan(0.5)
    expect(distance(bezierPoint(curve.p0, curve.p1, curve.p2, curve.p3, 0), p0)).toBe(0)
    expect(distance(bezierPoint(curve.p0, curve.p1, curve.p2, curve.p3, 1), p3)).toBeLessThan(1e-9)
  })

  it('es una curva y no una recta: es más larga que la distancia directa', () => {
    expect(CURVE_BEND).toBeGreaterThan(0)
    expect(curve.length).toBeGreaterThan(distance(p0, p3))
    expect(curve.length).toBeLessThan(distance(p0, p3) * 1.3)
  })

  it('con curvatura 0 es una recta', () => {
    const straight = buildCurve(p0, p3, 0)
    expect(straight.length).toBeCloseTo(distance(p0, p3), 3)
  })

  it('se curva siempre hacia arriba, venga de donde venga', () => {
    for (const [a, b] of [[{ x: 0, y: 0 }, { x: 500, y: 200 }], [{ x: 500, y: 200 }, { x: 0, y: 0 }], [{ x: 0, y: 300 }, { x: 600, y: 300 }]]) {
      const c = buildCurve(a, b)
      const middle = pointAtFraction(c, 0.5)
      const straightMiddle = { x: (a.x + b.x) / 2, y: (a.y + b.y) / 2 }
      expect(middle.y).toBeLessThan(straightMiddle.y)
    }
  })

  it('las fracciones se miden sobre el largo real: avanzar de a partes iguales da tramos casi iguales', () => {
    const steps = []
    for (let i = 0; i < 10; i += 1) {
      steps.push(distance(pointAtFraction(curve, i / 10), pointAtFraction(curve, (i + 1) / 10)))
    }
    const mean = steps.reduce((sum, value) => sum + value, 0) / steps.length
    for (const step of steps) {
      expect(Math.abs(step - mean) / mean).toBeLessThan(0.05)
    }
  })

  it('el punto avanza sin retroceder a lo largo de la curva', () => {
    let previous = 0
    for (let s = 0; s <= 1; s += 0.05) {
      const traveled = distance(pointAtFraction(curve, 0), pointAtFraction(curve, s))
      expect(traveled).toBeGreaterThanOrEqual(previous - 1e-6)
      previous = traveled
    }
  })
})

describe('segmento viajero (cometa)', () => {
  const curve = buildCurve({ x: 200, y: 400 }, { x: 800, y: 300 })

  it('mide el 8% del largo de la curva', () => {
    expect(COMET_LENGTH_FRACTION).toBe(0.08)
    const comet = cometSegments(curve, 0.6)
    const traced = comet.segments.reduce((sum, segment) => sum + distance(segment.from, segment.to), 0)
    expect(traced).toBeCloseTo(curve.length * COMET_LENGTH_FRACTION, 0)
    expect(traced / curve.length).toBeGreaterThan(0.075)
    expect(traced / curve.length).toBeLessThan(0.085)
  })

  it('la cabeza va en el punto pedido y el segmento termina ahí', () => {
    const comet = cometSegments(curve, 0.5)
    const expected = pointAtFraction(curve, 0.5)
    expect(distance(comet.head, expected)).toBeLessThan(1e-9)
    expect(distance(comet.segments.at(-1).to, expected)).toBeLessThan(1e-9)
  })

  it('al salir va creciendo desde el borde del recuadro, sin mostrar la línea completa', () => {
    const early = cometSegments(curve, 0.02)
    const traced = early.segments.reduce((sum, segment) => sum + distance(segment.from, segment.to), 0)
    expect(traced).toBeLessThan(curve.length * 0.03)
    expect(distance(early.segments[0].from, curve.p0)).toBeLessThan(1e-9)
  })

  it('la estela se desvanece hacia la cola: opacidad y grosor crecen hacia la cabeza', () => {
    const { segments } = cometSegments(curve, 0.7)
    for (let i = 1; i < segments.length; i += 1) {
      expect(segments[i].opacity).toBeGreaterThan(segments[i - 1].opacity)
      expect(segments[i].width).toBeGreaterThan(segments[i - 1].width)
    }
    expect(segments[0].opacity).toBeLessThan(0.1)
    expect(segments.at(-1).opacity).toBe(1)
  })

  it('los tramos se encadenan sin huecos', () => {
    const { segments } = cometSegments(curve, 0.7)
    for (let i = 1; i < segments.length; i += 1) {
      expect(distance(segments[i - 1].to, segments[i].from)).toBeLessThan(1e-9)
    }
  })
})
