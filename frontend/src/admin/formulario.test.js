import { describe, expect, it } from 'vitest'
import { FIELDS, cleanTexts, editableTexts, fieldErrors, hasChanges, saveMessage, validateTexts } from './formulario.js'

const LIMITS = {
  nombre_comun: 40, nombre_cientifico: 60, familia: 40, estado_conservacion: 40,
  alimentacion: 80, habitat: 120, descripcion: 200,
}

const SWAN = {
  codigo_clase: 'cisne_de_cuello_negro', nombre_comun: 'Cisne de Cuello Negro', nombre_cientifico: 'Cygnus melancoryphus',
  familia: 'Anatidae', estado_conservacion: 'Preocupación Menor (LC)', alimentacion: 'Herbívoro',
  habitat: 'Lagunas', descripcion: 'Ave acuática.',
}

describe('campos del formulario', () => {
  it('son los 7 textos de la ficha, sin el código de clase', () => {
    expect(FIELDS.map((field) => field.key)).toEqual(Object.keys(LIMITS))
    expect(Object.keys(editableTexts(SWAN))).not.toContain('codigo_clase')
  })
})

describe('validación igual a la del servidor', () => {
  it('textos correctos no tienen errores', () => {
    expect(validateTexts(editableTexts(SWAN), LIMITS)).toEqual({})
  })

  it('vacíos, con saltos de línea o demasiado largos se marcan por campo', () => {
    const errors = validateTexts({ ...SWAN, nombre_comun: '  ', habitat: 'uno\ndos', descripcion: 'x'.repeat(201) }, LIMITS)
    expect(Object.keys(errors).sort()).toEqual(['descripcion', 'habitat', 'nombre_comun'])
    expect(errors.descripcion).toBe('Tiene 201 caracteres y el máximo es 200.')
  })

  it('en el límite justo se acepta, y los espacios de los extremos no cuentan', () => {
    expect(validateTexts({ ...SWAN, descripcion: ` ${'x'.repeat(200)} ` }, LIMITS)).toEqual({})
    expect(cleanTexts({ ...SWAN, nombre_comun: '  Cisne  ' }).nombre_comun).toBe('Cisne')
  })
})

describe('cambios y mensajes', () => {
  it('solo cuenta como cambio un texto distinto, no los espacios', () => {
    const saved = editableTexts(SWAN)
    expect(hasChanges({ ...saved, familia: 'Anatidae ' }, saved)).toBe(false)
    expect(hasChanges({ ...saved, familia: 'Otra' }, saved)).toBe(true)
  })

  it('dice si se guardó, si la semilla no se pudo actualizar o por qué falló', () => {
    expect(saveMessage(200, { semilla: 'ok' }).kind).toBe('ok')
    expect(saveMessage(200, { semilla: 'No se pudo actualizar la semilla.' }).kind).toBe('aviso')
    expect(saveMessage(403, {}).text).toMatch(/equipo del tótem/)
    expect(saveMessage(422, { errores: { familia: 'x' } }).text).toMatch(/campos marcados/)
    expect(saveMessage(503, { errores: { _: 'La base está ocupada.' } }).text).toBe('La base está ocupada.')
  })
})

describe('errores que se muestran', () => {
  it('un error vacío del servidor no tapa el que calcula la página, y uno con texto sí se muestra', () => {
    const texts = { ...editableTexts(SWAN), nombre_comun: '' }
    expect(fieldErrors(texts, LIMITS, { nombre_comun: undefined }).nombre_comun).toBe('No puede quedar vacío.')
    expect(fieldErrors(editableTexts(SWAN), LIMITS, { familia: 'Ya existe.' })).toEqual({ familia: 'Ya existe.' })
  })
})
