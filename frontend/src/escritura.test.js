import { readFileSync } from 'node:fs'
import { describe, expect, it } from 'vitest'
import {
  ELEMENT_GAP_MS,
  FINAL_CURSOR_HOLD_MS,
  MS_PER_CHAR,
  MS_PER_CHAR_DESCRIPTION,
  SWEEP_MS,
  FICHA_LABELS,
  PHOTO_CAPTION,
  TYPED_ORDER,
  TYPING_MAX_MS,
  charTime,
  typingPhase,
  typingStartFor,
  SAFETY_MARGIN_MS,
  splitForTyping,
  typedTexts,
  typingPlan,
} from './escritura.js'

const shortBird = {
  nombre_comun: 'Queltehue',
  nombre_cientifico: 'Vanellus chilensis',
  familia: 'Charadriidae',
  estado_conservacion: 'Preocupación menor',
  alimentacion: 'Insectos',
  habitat: 'Praderas',
  descripcion: 'Ave de pradera.',
}

const longBird = {
  nombre_comun: 'Cisne de cuello negro',
  nombre_cientifico: 'Cygnus melancoryphus',
  familia: 'Anatidae',
  estado_conservacion: 'Preocupación menor (LC)',
  alimentacion: 'Plantas acuáticas, algas e invertebrados pequeños',
  habitat: 'Lagos, lagunas y humedales de agua dulce y salobre con vegetación',
  descripcion: 'x'.repeat(260),
}

describe('qué se escribe y en qué orden', () => {
  it('el orden es el de la ficha de arriba hacia abajo, con el nombre científico al final y sin familia', () => {
    expect(TYPED_ORDER).toEqual([
      'nombre',
      'alimentacion_etiqueta', 'alimentacion', 'habitat_etiqueta', 'habitat',
      'estado_etiqueta', 'estado',
      'descripcion_etiqueta', 'descripcion',
      'cientifico',
    ])
    expect(TYPED_ORDER).not.toContain('familia')
  })

  it('las preguntas hablan como el ave y el globo invita a buscarla en el recuadro', () => {
    expect(FICHA_LABELS).toEqual({
      alimentacion: '¿Qué como?',
      habitat: '¿Dónde vivo?',
      estado: '¿Cómo estoy?',
      descripcion: '¿Sabías que...?',
    })
    expect(PHOTO_CAPTION).toBe('¡Búscame en el recuadro!')
  })

  it('cada texto sale de los datos del ave', () => {
    const texts = typedTexts(shortBird)
    // la etiqueta del encabezado se quito a pedido del profesor
    expect(texts.encabezado).toBeUndefined()
    expect(Object.values(texts).join(' ')).not.toMatch(/objetivo elegido/i)
    expect(texts.nombre).toBe('Queltehue')
    expect(texts.estado_etiqueta).toBe('¿Cómo estoy?')
    expect(texts.alimentacion_etiqueta).toBe('¿Qué como?')
    expect(texts.cientifico).toBe('Vanellus chilensis')
    // la familia no se muestra en la ficha
    expect(texts.familia).toBeUndefined()
    expect(texts.estado).toBe('Preocupación menor')
    expect(texts.descripcion).toBe('Ave de pradera.')
  })

  it('los datos que faltan quedan vacíos y no fallan', () => {
    const empty = typedTexts({})
    expect(empty.nombre).toBe('')
    expect(empty.cientifico).toBe('')
    expect(empty.descripcion).toBe('')
  })

  it('cada texto empieza justo cuando termina el anterior, más la pausa', () => {
    const plan = typingPlan(typedTexts(shortBird))
    for (let i = 1; i < TYPED_ORDER.length; i += 1) {
      const before = plan.items[TYPED_ORDER[i - 1]]
      const item = plan.items[TYPED_ORDER[i]]
      expect(item.start).toBeCloseTo(before.start + before.length * before.msPerChar + ELEMENT_GAP_MS, 6)
    }
  })

  it('la escritura empieza cuando termina el barrido, con el nombre primero', () => {
    const plan = typingPlan(typedTexts(shortBird))
    expect(plan.items.nombre.start).toBe(SWEEP_MS)
    expect(plan.items.encabezado).toBeUndefined()
  })

  it('un texto vacío se salta y el siguiente ocupa su lugar', () => {
    const plan = typingPlan(typedTexts({ ...shortBird, habitat: '' }))
    expect(plan.items.habitat).toBeUndefined()
    const label = plan.items.habitat_etiqueta
    expect(plan.items.estado_etiqueta.start).toBeCloseTo(label.start + label.length * label.msPerChar + ELEMENT_GAP_MS, 6)
  })
})

describe('velocidad de la escritura', () => {
  it('si todo cabe, los nombres y campos van a 25 ms y la descripción a 10 ms por letra', () => {
    const plan = typingPlan({ nombre: 'Cisne', habitat: 'Lagunas', descripcion_etiqueta: '¿Sabías que...?', descripcion: 'Ave acuática.' })
    expect(plan.factor).toBe(1)
    expect(plan.items.nombre.msPerChar).toBe(MS_PER_CHAR)
    expect(plan.items.habitat.msPerChar).toBe(MS_PER_CHAR)
    expect(plan.items.descripcion.msPerChar).toBe(MS_PER_CHAR_DESCRIPTION)
  })

  it('con los textos reales de una ficha no cabe a esa velocidad y se escala', () => {
    const plan = typingPlan(typedTexts(shortBird))
    expect(plan.factor).toBeLessThan(1)
    expect(plan.factor).toBeGreaterThan(0)
  })

  it('con un texto largo las velocidades bajan en la misma proporción', () => {
    const plan = typingPlan(typedTexts(longBird))
    expect(plan.factor).toBeLessThan(1)
    expect(plan.items.nombre.msPerChar).toBeCloseTo(MS_PER_CHAR * plan.factor, 6)
    expect(plan.items.descripcion.msPerChar).toBeCloseTo(MS_PER_CHAR_DESCRIPTION * plan.factor, 6)
    expect(plan.items.nombre.msPerChar / plan.items.descripcion.msPerChar).toBeCloseTo(MS_PER_CHAR / MS_PER_CHAR_DESCRIPTION, 6)
  })

  it('la escritura nunca pasa del tope aunque la descripción sea muy larga', () => {
    const huge = typingPlan(typedTexts({ ...longBird, descripcion: 'x'.repeat(2000) }))
    expect(huge.typingEndMs).toBeLessThanOrEqual(SWEEP_MS + TYPING_MAX_MS + 1e-6)
    expect(typingPlan(typedTexts(longBird)).typingEndMs).toBeLessThanOrEqual(SWEEP_MS + TYPING_MAX_MS + 1e-6)
  })

  it('un texto corto termina antes del máximo', () => {
    const plan = typingPlan({ nombre: 'Cisne', descripcion: 'Ave.' })
    expect(plan.typingEndMs).toBeLessThan(SWEEP_MS + TYPING_MAX_MS)
  })

  it('la letra número i aparece a su hora, una detrás de otra', () => {
    const item = typingPlan(typedTexts(shortBird)).items.nombre
    expect(charTime(item, 0)).toBe(item.start)
    expect(charTime(item, 4)).toBe(item.start + 4 * item.msPerChar)
  })
})

describe('el cursor', () => {
  it('solo el último texto lo mantiene al terminar, los demás lo sueltan tras la pausa', () => {
    const plan = typingPlan(typedTexts(shortBird))
    // el ultimo texto es el nombre cientifico, al final de la ficha
    expect(plan.items.cientifico.hold).toBe(FINAL_CURSOR_HOLD_MS)
    expect(plan.items.descripcion.hold).toBe(ELEMENT_GAP_MS)
    expect(plan.items.nombre.hold).toBe(ELEMENT_GAP_MS)
  })
})

describe('cámara lenta (?lento)', () => {
  it('con factor 4 todos los tiempos se multiplican por 4', () => {
    const normal = typingPlan(typedTexts(longBird), 1)
    const slow = typingPlan(typedTexts(longBird), 4)
    expect(slow.typingEndMs).toBeCloseTo(normal.typingEndMs * 4, 6)
    for (const key of TYPED_ORDER) {
      expect(slow.items[key].start).toBeCloseTo(normal.items[key].start * 4, 6)
      expect(slow.items[key].msPerChar).toBeCloseTo(normal.items[key].msPerChar * 4, 6)
      expect(slow.items[key].hold).toBeCloseTo(normal.items[key].hold * 4, 6)
    }
  })
})

describe('cómo se parte un texto', () => {
  it('cuenta todas las letras, espacios incluidos, en orden', () => {
    const { parts, length } = splitForTyping('Cisne de cuello')
    expect(length).toBe(15)
    const flat = parts.flatMap((part) => (part.space ? [part] : part.chars))
    expect(flat.map((c) => c.i)).toEqual(Array.from({ length: 15 }, (_, i) => i))
    expect(flat.map((c) => c.ch).join('')).toBe('Cisne de cuello')
  })

  it('cada palabra va en su bloque y los espacios aparte', () => {
    const { parts } = splitForTyping('a bc')
    expect(parts.map((p) => (p.space ? 'espacio' : p.chars.map((c) => c.ch).join('')))).toEqual(['a', 'espacio', 'bc'])
  })

  it('un texto vacío no tiene letras', () => {
    expect(splitForTyping('')).toEqual({ parts: [], length: 0 })
    expect(splitForTyping(undefined).length).toBe(0)
  })

  it('las tildes y la eñe cuentan como una letra', () => {
    expect(splitForTyping('Alimentación').length).toBe(12)
  })
})

describe('la escritura siempre termina con el texto completo', () => {
  const plan = typingPlan(typedTexts(longBird))
  const end = plan.typingEndMs

  it('mientras se escribe está en la fase 0', () => {
    expect(typingPhase(0, end)).toBe(0)
    expect(typingPhase(end - 1, end)).toBe(0)
    expect(typingPhase(end + SAFETY_MARGIN_MS - 1, end)).toBe(0)
  })

  it('pasado el tiempo previsto más un margen, el texto se fuerza completo (fase 1)', () => {
    expect(typingPhase(end + SAFETY_MARGIN_MS, end)).toBe(1)
  })

  it('después del cursor final todo queda terminado (fase 2), y no vuelve atrás', () => {
    expect(typingPhase(end + FINAL_CURSOR_HOLD_MS + SAFETY_MARGIN_MS, end)).toBe(2)
    expect(typingPhase(end * 10, end)).toBe(2)
  })

  it('si algo interrumpe la escritura, el texto queda completo al tiro', () => {
    expect(typingPhase(0, end, true)).toBe(2)
    expect(typingPhase(10, end, true)).toBe(2)
  })

  it('con cámara lenta los márgenes también se alargan', () => {
    const slowEnd = typingPlan(typedTexts(longBird), 4).typingEndMs
    expect(typingPhase(slowEnd + SAFETY_MARGIN_MS, slowEnd, false, 4)).toBe(0)
    expect(typingPhase(slowEnd + SAFETY_MARGIN_MS * 4, slowEnd, false, 4)).toBe(1)
  })

  it('datos nuevos de la misma ave a mitad de la escritura no reinician el reloj', () => {
    let state = typingStartFor(null, 1, 1000)
    const first = state
    // Llegan datos cada segundo mientras se escribe, con el plan recalculado cada vez
    for (const now of [1300, 1700, 2100, 2500, 3300]) {
      state = typingStartFor(state, 1, now)
      const updated = typingPlan(typedTexts({ ...longBird, familia: 'Anatidae' }))
      expect(state).toBe(first)
      expect(updated.typingEndMs).toBeGreaterThan(0)
    }
    expect(state.startedAt).toBe(1000)
    // Al pasar el tiempo de la escritura, el texto queda completo
    const phaseAtEnd = typingPhase(1000 + end + SAFETY_MARGIN_MS + 1 - 1000, end)
    expect(phaseAtEnd).toBeGreaterThanOrEqual(1)
  })

  it('aunque las actualizaciones cambien un poco el largo del plan, el texto termina completo', () => {
    let state = typingStartFor(null, 7, 0)
    let latestEnd = end
    for (let now = 100; now <= 4000; now += 100) {
      state = typingStartFor(state, 7, now)
      latestEnd = typingPlan(typedTexts({ ...longBird, descripcion: 'x'.repeat(240 + (now % 40)) })).typingEndMs
    }
    expect(state.startedAt).toBe(0)
    expect(typingPhase(latestEnd + SAFETY_MARGIN_MS, latestEnd)).toBeGreaterThanOrEqual(1)
  })

  it('cambiar de ave sí empieza de nuevo', () => {
    const first = typingStartFor(null, 1, 1000)
    const next = typingStartFor(first, 2, 2500)
    expect(next).toEqual({ key: 2, startedAt: 2500 })
  })
})

describe('velocidad con las 6 especies reales', () => {
  const species = JSON.parse(readFileSync(new URL('../../data/semilla_especies.json', import.meta.url), 'utf8'))
  const list = Array.isArray(species) ? species : species.especies

  it('el tope es de 3000 ms y las pausas de 40 ms, en la misma proporción que antes (de 4500 y 60)', () => {
    expect(TYPING_MAX_MS).toBe(3000)
    expect(ELEMENT_GAP_MS).toBe(40)
    expect(ELEMENT_GAP_MS / TYPING_MAX_MS).toBeCloseTo(60 / 4500, 5)
  })

  it('la última letra de cada especie sale antes de 3,5 s a velocidad normal', () => {
    expect(list).toHaveLength(6)
    for (const bird of list) {
      const plan = typingPlan(typedTexts(bird))
      expect(plan.typingEndMs).toBeLessThan(3500)
      expect(plan.typingEndMs).toBeLessThanOrEqual(SWEEP_MS + TYPING_MAX_MS + 1e-6)
    }
  })

  it('con los textos cortos de la ficha infantil las letras van entre 9 y 25 ms y el dato curioso 2,5 veces más rápido', () => {
    // los textos son mas cortos que antes, cada letra va un poco mas lenta y la ficha igual termina antes de 3,5 s
    for (const bird of list) {
      const plan = typingPlan(typedTexts(bird))
      expect(plan.items.nombre.msPerChar).toBeGreaterThan(9)
      expect(plan.items.nombre.msPerChar).toBeLessThanOrEqual(MS_PER_CHAR)
      expect(plan.items.descripcion.msPerChar / plan.items.nombre.msPerChar).toBeCloseTo(MS_PER_CHAR_DESCRIPTION / MS_PER_CHAR, 5)
    }
  })

  it('con cámara lenta 4 todo dura 4 veces más', () => {
    const bird = list[0]
    expect(typingPlan(typedTexts(bird), 4).typingEndMs).toBeCloseTo(typingPlan(typedTexts(bird), 1).typingEndMs * 4, 6)
  })
})
