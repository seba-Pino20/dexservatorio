import { useCallback, useEffect, useState } from 'react'
import { cardTexts, columnBars, hourLabel, isEmpty, labelStep, rowBars } from './graficos.js'

const DATA_URL = '/api/estadisticas'
const CSV_URL = '/api/estadisticas.csv'
// medidas internas de los svg, se escalan al ancho de la pantalla
const CHART_WIDTH = 1000
const CHART_HEIGHT = 260
const AXIS_LEFT = 48
const AXIS_BOTTOM = 34
// espacio sobre el grafico para que el numero de la linea de arriba no quede cortado
const AXIS_TOP = 14
const ROW_HEIGHT = 44
const ROW_LABEL_WIDTH = 260

function ColumnChart({ title, items, maxLabels }) {
  const plotWidth = CHART_WIDTH - AXIS_LEFT
  const { top, ticks, bars } = columnBars(
    items.map((item) => item.value),
    { width: plotWidth, height: CHART_HEIGHT },
  )
  const every = labelStep(items.length, maxLabels)
  return (
    <figure className="chart">
      <figcaption>{title}</figcaption>
      <svg viewBox={`0 ${-AXIS_TOP} ${CHART_WIDTH} ${AXIS_TOP + CHART_HEIGHT + AXIS_BOTTOM}`} role="img" aria-label={title}>
        {ticks.map((tick) => {
          const y = CHART_HEIGHT - (tick / top) * CHART_HEIGHT
          return (
            <g key={tick} className="grid">
              <line x1={AXIS_LEFT} x2={CHART_WIDTH} y1={y} y2={y} />
              <text x={AXIS_LEFT - 8} y={y + 5} textAnchor="end">
                {tick}
              </text>
            </g>
          )
        })}
        {bars.map((bar, index) => (
          <g key={items[index].label}>
            <rect
              className={bar.zero ? 'bar bar-zero' : 'bar'}
              x={AXIS_LEFT + bar.x}
              y={bar.y}
              width={bar.width}
              height={bar.height}
            >
              <title>{`${items[index].label}: ${bar.value}`}</title>
            </rect>
            {index % every === 0 && (
              <text
                className="axis-label"
                x={AXIS_LEFT + bar.x + bar.width / 2}
                y={CHART_HEIGHT + 24}
                textAnchor="middle"
              >
                {items[index].label}
              </text>
            )}
          </g>
        ))}
      </svg>
    </figure>
  )
}

function RowChart({ title, items }) {
  const plotWidth = CHART_WIDTH - ROW_LABEL_WIDTH - 60
  const { bars } = rowBars(
    items.map((item) => item.value),
    { width: plotWidth, rowHeight: ROW_HEIGHT },
  )
  const height = items.length * ROW_HEIGHT
  return (
    <figure className="chart">
      <figcaption>{title}</figcaption>
      <svg viewBox={`0 0 ${CHART_WIDTH} ${height}`} role="img" aria-label={title}>
        {bars.map((bar, index) => (
          <g key={items[index].label}>
            <text className="row-label" x={ROW_LABEL_WIDTH - 12} y={bar.y + bar.height / 2 + 6} textAnchor="end">
              {items[index].label}
            </text>
            <rect
              className={bar.zero ? 'bar bar-zero' : 'bar'}
              x={ROW_LABEL_WIDTH + bar.x}
              y={bar.y}
              width={bar.width}
              height={bar.height}
            >
              <title>{`${items[index].label}: ${bar.value}`}</title>
            </rect>
            <text className="row-value" x={ROW_LABEL_WIDTH + bar.width + 10} y={bar.y + bar.height / 2 + 6}>
              {bar.value}
            </text>
          </g>
        ))}
      </svg>
    </figure>
  )
}

// lee el resumen del servidor, los errores salen con un texto para mostrar en la pagina
async function fetchStats() {
  let response
  try {
    response = await fetch(DATA_URL, { cache: 'no-store' })
  } catch {
    throw new Error('No hay conexión con el servidor.')
  }
  if (response.status === 403) {
    throw new Error('Esta página solo se puede abrir desde el equipo del tótem.')
  }
  if (!response.ok) {
    throw new Error('No se pudieron leer los avistamientos. Intente de nuevo en un momento.')
  }
  return response.json()
}

function Card({ label, value }) {
  return (
    <div className="card">
      <div className="card-label">{label}</div>
      <div className="card-value">{value}</div>
    </div>
  )
}

function Estadisticas() {
  const [data, setData] = useState(null)
  const [error, setError] = useState(null)
  const [loading, setLoading] = useState(true)

  // se pide de nuevo solo con el boton actualizar, la pagina no consulta sola cada tanto
  const load = useCallback(
    () =>
      fetchStats()
        .then((result) => {
          setData(result)
          setError(null)
        })
        .catch((problem) => setError(problem.message))
        .finally(() => setLoading(false)),
    [],
  )

  useEffect(() => {
    fetchStats()
      .then(setData)
      .catch((problem) => setError(problem.message))
      .finally(() => setLoading(false))
  }, [])

  const texts = cardTexts(data)
  const empty = isEmpty(data)

  return (
    <main className="stats">
      <header className="stats-header">
        <h1>Estadísticas de avistamientos</h1>
        <div className="actions">
          <button
            type="button"
            onClick={() => {
              setLoading(true)
              load()
            }}
            disabled={loading}
          >
            {loading ? 'Actualizando…' : 'Actualizar'}
          </button>
          {!empty && (
            <a className="button" href={CSV_URL} download>
              Descargar CSV
            </a>
          )}
        </div>
      </header>

      {error && (
        <p className="notice" role="alert">
          {error}
        </p>
      )}

      {data && (
        <>
          <section className="cards" aria-label="Resumen">
            <Card label="Total de avistamientos" value={texts.total} />
            <Card label="Especies registradas" value={texts.especies} />
            <Card label="Especie más vista" value={texts.masVista} />
            <Card label="Último avistamiento" value={texts.ultimo} />
          </section>

          {empty ? (
            <p className="empty">Aún no hay avistamientos registrados.</p>
          ) : (
            <>
              <section className="charts">
                <RowChart
                  title="Avistamientos por especie"
                  items={data.por_especie.map((item) => ({ label: item.nombre, value: item.cantidad }))}
                />
                <ColumnChart
                  title="Avistamientos por hora del día"
                  items={data.por_hora.map((item) => ({ label: hourLabel(item.hora), value: item.cantidad }))}
                  maxLabels={12}
                />
                <ColumnChart
                  title={`Avistamientos por día, últimos ${data.por_dia.length} días`}
                  items={data.por_dia.map((item) => ({ label: item.etiqueta, value: item.cantidad }))}
                  maxLabels={10}
                />
              </section>

              <section className="recent">
                <h2>Últimos {data.ultimos.length} avistamientos</h2>
                <table>
                  <thead>
                    <tr>
                      <th scope="col">Especie</th>
                      <th scope="col">Fecha</th>
                      <th scope="col">Hora</th>
                    </tr>
                  </thead>
                  <tbody>
                    {data.ultimos.map((row, index) => (
                      <tr key={`${row.fecha} ${row.hora} ${index}`}>
                        <td>{row.especie}</td>
                        <td>{row.fecha}</td>
                        <td>{row.hora}</td>
                      </tr>
                    ))}
                  </tbody>
                </table>
              </section>
            </>
          )}

          <footer className="stats-footer">
            Horas en hora local del equipo ({data.zona_horaria}). Datos al {data.generado}.
          </footer>
        </>
      )}
    </main>
  )
}

export default Estadisticas
