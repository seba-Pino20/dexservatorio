import { useCallback, useEffect, useState } from 'react'
import { FIELDS, cleanTexts, editableTexts, fieldErrors, hasChanges, saveMessage, validateTexts } from './formulario.js'

const LIST_URL = '/api/admin/especies'
const ADMIN_HEADER = 'X-Dexservatorio-Admin'

async function fetchSpecies() {
  let response
  try {
    response = await fetch(LIST_URL, { cache: 'no-store' })
  } catch {
    throw new Error('No hay conexión con el servidor.')
  }
  if (response.status === 403) {
    throw new Error('Este panel solo se puede abrir desde el equipo del tótem.')
  }
  if (!response.ok) {
    throw new Error('No se pudieron leer las especies. Intente de nuevo en un momento.')
  }
  return response.json()
}

// panel para editar los textos de las fichas de las 6 especies, no agrega ni borra especies
function Admin() {
  const [data, setData] = useState(null)
  const [loadError, setLoadError] = useState('')
  const [code, setCode] = useState(null)
  const [texts, setTexts] = useState({})
  const [serverErrors, setServerErrors] = useState({})
  const [message, setMessage] = useState(null)
  const [saving, setSaving] = useState(false)

  const load = useCallback((keepCode) => {
    return fetchSpecies()
      .then((result) => {
        setData(result)
        setLoadError('')
        const chosen = result.especies.find((item) => item.codigo_clase === keepCode) || result.especies[0]
        setCode(chosen ? chosen.codigo_clase : null)
        setTexts(editableTexts(chosen))
        setServerErrors({})
      })
      .catch((error) => setLoadError(error.message))
  }, [])

  useEffect(() => {
    load(null)
  }, [load])

  const species = data ? data.especies : []
  const limits = data ? data.limites : {}
  const saved = species.find((item) => item.codigo_clase === code)
  const errors = fieldErrors(texts, limits, serverErrors)
  const changed = saved ? hasChanges(texts, editableTexts(saved)) : false

  function choose(nextCode) {
    if (changed && !window.confirm('Hay cambios sin guardar. ¿Descartarlos?')) {
      return
    }
    setCode(nextCode)
    setTexts(editableTexts(species.find((item) => item.codigo_clase === nextCode)))
    setServerErrors({})
    setMessage(null)
  }

  function update(key, value) {
    setTexts((previous) => ({ ...previous, [key]: value }))
    // se borra la clave, con un valor undefined el error del servidor tapaba el que calcula la pagina
    setServerErrors((previous) => {
      const next = { ...previous }
      delete next[key]
      return next
    })
  }

  async function save(event) {
    event.preventDefault()
    if (Object.keys(validateTexts(texts, limits)).length > 0) {
      setMessage({ kind: 'error', text: 'Revise los campos marcados.' })
      return
    }
    setSaving(true)
    let status = 0
    let body = {}
    try {
      const response = await fetch(`${LIST_URL}/${encodeURIComponent(code)}`, {
        method: 'PUT',
        headers: { 'Content-Type': 'application/json', [ADMIN_HEADER]: '1' },
        body: JSON.stringify(cleanTexts(texts)),
      })
      status = response.status
      body = await response.json().catch(() => ({}))
    } catch {
      body = { errores: { _: 'No hay conexión con el servidor.' } }
    }
    setSaving(false)
    setMessage(saveMessage(status, body))
    if (status === 422) {
      setServerErrors(body.errores || {})
    } else if (status === 200) {
      await load(code)
    }
  }

  return (
    <main className="admin">
      <header className="admin-header">
        <h1>Administración de fichas</h1>
        <p className="admin-note">
          Aquí se editan los textos de las 6 especies. No se agregan ni borran especies, porque eso exige entrenar de
          nuevo el modelo. Los avistamientos no se modifican desde aquí.
        </p>
      </header>

      {loadError && <p className="admin-message is-error">{loadError}</p>}

      {data && (
        <div className="admin-body">
          <nav className="species-list" aria-label="Especies">
            {species.map((item) => (
              <button
                key={item.codigo_clase}
                type="button"
                className={item.codigo_clase === code ? 'is-current' : ''}
                onClick={() => choose(item.codigo_clase)}
              >
                {item.nombre_comun}
                <span className="species-code">{item.codigo_clase}</span>
              </button>
            ))}
          </nav>

          {saved && (
            <form className="species-form" onSubmit={save} noValidate>
              <h2>
                {saved.nombre_comun} <span className="species-code">{saved.codigo_clase}</span>
              </h2>
              {FIELDS.map(({ key, label, data, multiline }) => {
                const value = texts[key] ?? ''
                const limit = limits[key]
                const Input = multiline ? 'textarea' : 'input'
                return (
                  <label key={key} className={`field${errors[key] ? ' has-error' : ''}`}>
                    <span className="field-label">
                      <span>
                        {label} <small className="field-data">({data})</small>
                      </span>
                      <span className="field-count">
                        {value.trim().length}/{limit}
                      </span>
                    </span>
                    <Input
                      value={value}
                      rows={multiline ? (key === 'descripcion' ? 5 : 2) : undefined}
                      onChange={(event) => update(key, event.target.value)}
                    />
                    {errors[key] && <span className="field-error">{errors[key]}</span>}
                  </label>
                )
              })}
              <div className="form-actions">
                <button type="submit" disabled={saving || !changed}>
                  {saving ? 'Guardando…' : 'Guardar'}
                </button>
                <button type="button" disabled={saving || !changed} onClick={() => choose(code)}>
                  Descartar cambios
                </button>
              </div>
              {message && <p className={`admin-message is-${message.kind}`}>{message.text}</p>}
            </form>
          )}
        </div>
      )}
    </main>
  )
}

export default Admin
