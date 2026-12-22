// logica pura del formulario de las fichas, sin react, el servidor vuelve a validar todo al guardar
import { FICHA_LABELS } from '../escritura.js'

// los textos editables, label es el titulo que ve el visitante y data el nombre
// del dato, asi el personal sabe donde aparece cada texto, familia no sale en la ficha
export const FIELDS = [
  { key: 'nombre_comun', label: 'Título de la ficha', data: 'nombre común', multiline: false },
  { key: 'nombre_cientifico', label: 'Línea al pie de la ficha', data: 'nombre científico', multiline: false },
  { key: 'familia', label: 'Familia', data: 'no se muestra en la ficha', multiline: false },
  { key: 'estado_conservacion', label: FICHA_LABELS.estado, data: 'estado de conservación', multiline: false },
  { key: 'alimentacion', label: FICHA_LABELS.alimentacion, data: 'alimentación', multiline: false },
  { key: 'habitat', label: FICHA_LABELS.habitat, data: 'hábitat', multiline: true },
  { key: 'descripcion', label: FICHA_LABELS.descripcion, data: 'descripción', multiline: true },
]

const CONTROL_CHARS = /\p{C}/u

// solo los textos editables de una especie, para el formulario y para enviar
export function editableTexts(species) {
  return Object.fromEntries(FIELDS.map(({ key }) => [key, String(species?.[key] ?? '')]))
}

// un mensaje por campo con problema, igual a las reglas del servidor
export function validateTexts(texts, limits) {
  const errors = {}
  for (const { key } of FIELDS) {
    const value = String(texts[key] ?? '').trim()
    const limit = limits[key]
    if (!value) {
      errors[key] = 'No puede quedar vacío.'
    } else if (CONTROL_CHARS.test(value)) {
      errors[key] = 'No use saltos de línea ni tabulaciones.'
    } else if (limit && value.length > limit) {
      errors[key] = `Tiene ${value.length} caracteres y el máximo es ${limit}.`
    }
  }
  return errors
}

export function hasChanges(texts, saved) {
  return FIELDS.some(({ key }) => String(texts[key] ?? '').trim() !== String(saved[key] ?? '').trim())
}

// lo que se envia al servidor, sin espacios sobrantes
export function cleanTexts(texts) {
  return Object.fromEntries(FIELDS.map(({ key }) => [key, String(texts[key] ?? '').trim()]))
}

// mensaje para el personal segun la respuesta del servidor al guardar
export function saveMessage(status, body) {
  if (status === 200) {
    return body.semilla === 'ok'
      ? { kind: 'ok', text: 'Guardado. La ficha del tótem lo muestra en unos segundos.' }
      : { kind: 'aviso', text: `Guardado en la base. ${body.semilla}` }
  }
  if (status === 403) {
    return { kind: 'error', text: 'Este panel solo se puede usar desde el equipo del tótem.' }
  }
  if (status === 422) {
    return { kind: 'error', text: 'Revise los campos marcados.' }
  }
  const detail = body?.errores?._
  return { kind: 'error', text: detail || 'No se pudo guardar. Intente de nuevo en un momento.' }
}

// errores que se muestran, los de la pagina y los que devolvio el servidor, un error vacio del servidor no tapa al otro
export function fieldErrors(texts, limits, serverErrors = {}) {
  const fromServer = Object.fromEntries(Object.entries(serverErrors).filter(([, text]) => Boolean(text)))
  return { ...validateTexts(texts, limits), ...fromServer }
}
