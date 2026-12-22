// indicador del modo desfile, un punto por ave a la vista, el de la ficha actual resaltado, y el texto "2 de 5"
// los puntos no son la unica senal, el texto dice lo mismo y es lo que lee un lector de pantalla
// el contenedor queda siempre en la pagina y solo se oculta, porque agregar o quitar un elemento del panel hace que el
// navegador reinicie el paisaje de la foto, que es un contenedor con unidades cqh
function ParadeIndicator({ index, total }) {
  const active = total >= 2
  const dots = active ? Array.from({ length: total }, (_, i) => i + 1) : []
  return (
    <div
      className={`parade-indicator${active ? '' : ' is-off'}`}
      role="status"
      aria-live="polite"
      aria-hidden={!active}
    >
      {active && (
        <>
          <span className="parade-dots" aria-hidden="true">
            {dots.map((number) => (
              <span key={number} className={`parade-dot${number === index ? ' is-current' : ''}`} />
            ))}
          </span>
          <span className="parade-count">{`${index} de ${total}`}</span>
        </>
      )}
    </div>
  )
}

export default ParadeIndicator
