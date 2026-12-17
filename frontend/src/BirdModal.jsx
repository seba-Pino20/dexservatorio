import { useEffect, useRef, useState } from 'react'
import TypeText from './TypeText.jsx'
import { typedTexts, typingPhase, typingPlan, typingStartFor } from './escritura.js'
import { EMPTY_TEXT, EMPTY_TITLE, animationVariables, nextEntry, prefersReducedMotion } from './ficha.js'

function BirdModal({ bird, lastBird, sequence = null, onTypingChange }) {
  const activeBird = bird || lastBird
  const isVisible = Boolean(bird)

  // la animacion de entrada se repite solo cuando aparece una ave, no cada vez que se actualiza la misma
  const code = isVisible ? bird.codigo_clase : null
  const [entry, setEntry] = useState({ code: null, key: 0, held: false, arriveAt: 0, sequenceId: null })
  if (entry.code !== code) {
    setEntry(nextEntry(entry, code, sequence))
  }

  // si la ficha aparece porque una pista se acaba de confirmar, espera a que llegue el trazo viajero
  const [releasedKey, setReleasedKey] = useState(-1)
  const held = entry.held && releasedKey !== entry.key
  useEffect(() => {
    if (!held) {
      return undefined
    }
    let frameId = 0

    function wait() {
      if (performance.now() >= entry.arriveAt) {
        setReleasedKey(entry.key)
      } else {
        frameId = requestAnimationFrame(wait)
      }
    }

    frameId = requestAnimationFrame(wait)
    return () => cancelAnimationFrame(frameId)
  }, [held, entry.arriveAt, entry.key])

  // que se escribe, cuando y a que velocidad
  const texts = typedTexts(activeBird || {})
  // es un calculo corto con numeros, lo que ahorra trabajo es TypeText, que no se vuelve a dibujar si sus datos no cambian
  const plan = typingPlan(texts)
  const typingEndMs = plan.typingEndMs
  const typingChange = useRef(onTypingChange)
  useEffect(() => {
    typingChange.current = onTypingChange
  }, [onTypingChange])

  // mientras se escribe, el carrusel no rota la ficha, ademas se vigila la escritura, pase lo que pase, datos nuevos de la
  // misma ave, animaciones canceladas, cuadros perdidos, al pasar el tiempo previsto el texto queda completo, y si algo
  // la interrumpe el texto completo se muestra de inmediato, solo cambiar de ave empieza de nuevo
  const asideRef = useRef(null)
  const startRef = useRef(null)
  const endRef = useRef(typingEndMs)
  const [typedState, setTypedState] = useState({ key: -1, phase: 0 })
  const phase = typedState.key === entry.key ? typedState.phase : 0
  useEffect(() => {
    endRef.current = typingEndMs
  }, [typingEndMs])

  const typingEnabled = entry.code !== null && !held && !prefersReducedMotion()
  useEffect(() => {
    if (!typingEnabled) {
      return undefined
    }
    startRef.current = typingStartFor(startRef.current, entry.key, performance.now())
    const { startedAt } = startRef.current
    const key = entry.key
    const panel = asideRef.current
    let frameId = 0
    let current = 0
    let announcedEnd = false
    if (typingChange.current) {
      typingChange.current(true)
    }

    function announceEnd() {
      if (!announcedEnd) {
        announcedEnd = true
        if (typingChange.current) {
          typingChange.current(false)
        }
      }
    }

    function setPhase(next) {
      if (next > current) {
        current = next
        setTypedState({ key, phase: next })
      }
    }

    function watch() {
      const elapsed = performance.now() - startedAt
      if (elapsed >= endRef.current) {
        announceEnd()
      }
      setPhase(typingPhase(elapsed, endRef.current))
      if (current < 2) {
        frameId = requestAnimationFrame(watch)
      }
    }

    // si el navegador cancela las animaciones de la ficha, el texto no puede quedar a medias
    function onCancel() {
      announceEnd()
      setPhase(typingPhase(0, 0, true))
    }

    if (panel) {
      panel.addEventListener('animationcancel', onCancel)
    }
    frameId = requestAnimationFrame(watch)
    return () => {
      cancelAnimationFrame(frameId)
      if (panel) {
        panel.removeEventListener('animationcancel', onCancel)
      }
      announceEnd()
    }
  }, [typingEnabled, entry.key])

  function typed(key, as, className) {
    // un dato que falta, texto vacio, no tiene tiempos, y no se escribe nada
    const item = plan.items[key] || { start: 0, msPerChar: 0, hold: 0 }
    return (
      <TypeText
        as={as}
        className={className}
        text={texts[key]}
        start={item.start}
        msPerChar={item.msPerChar}
        hold={item.hold}
      />
    )
  }

  return (
    <>
      {/* sin aves el panel no desaparece, asi el video no cambia de tamano, muestra un mensaje tranquilo */}
      <div className={`panel-empty ${isVisible ? 'is-hidden' : 'is-visible'}`} aria-hidden={isVisible}>
        <p className="panel-empty-title">{EMPTY_TITLE}</p>
        <p className="panel-empty-text">{EMPTY_TEXT}</p>
      </div>
      <aside
      key={entry.key}
      ref={asideRef}
      className={`bird-panel ${isVisible ? 'is-visible' : 'is-hidden'}${held ? ' is-held' : ''}${phase >= 1 ? ' is-typed' : ''}${phase >= 2 ? ' is-calm' : ''}`}
      style={animationVariables()}
      aria-hidden={!isVisible || held}
    >
      {activeBird && (
        <div className="bird-card">
          <div className="thumbnail-frame">
            {activeBird.miniatura ? (
              <img
                className="bird-thumbnail"
                src={activeBird.miniatura}
                alt={activeBird.nombre_comun}
              />
            ) : (
              <div className="thumbnail-placeholder">Sin miniatura</div>
            )}
          </div>

          <header className="species-header">
            {typed('nombre', 'h1', 'common-name')}
            {typed('cientifico', 'p', 'scientific-name')}
          </header>

          <dl className="species-details">
            <div className="detail-row">
              {typed('familia_etiqueta', 'dt')}
              {typed('familia', 'dd')}
            </div>
            <div className="detail-row">
              {typed('estado_etiqueta', 'dt')}
              {typed('estado', 'dd')}
            </div>
            <div className="detail-row">
              {typed('alimentacion_etiqueta', 'dt')}
              {typed('alimentacion', 'dd')}
            </div>
            <div className="detail-row">
              {typed('habitat_etiqueta', 'dt')}
              {typed('habitat', 'dd')}
            </div>
          </dl>

          <section className="species-description">
            {typed('descripcion_etiqueta', 'h2')}
            {typed('descripcion', 'p')}
          </section>
        </div>
      )}
      </aside>
    </>
  )
}

export default BirdModal
