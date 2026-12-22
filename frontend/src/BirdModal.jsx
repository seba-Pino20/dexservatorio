import { useEffect, useRef, useState } from 'react'
import TypeText from './TypeText.jsx'
import { PHOTO_CAPTION, typedTexts, typingPhase, typingPlan, typingStartFor } from './escritura.js'
import { FoodIcon, Landscape, NestIcon, ShieldIcon, StarIcon } from './FichaDibujos.jsx'
import { EMPTY_TEXT, EMPTY_TITLE, animationVariables, nextEntry, prefersReducedMotion, showsEmptyMessage } from './ficha.js'
import { paradeVariables } from './desfile.js'

// parade indica que esta el modo desfile, leaving que la ficha se esta yendo para dar paso a la siguiente ave
function BirdModal({ bird, lastBird, sequence = null, onTypingChange, parade = false, leaving = false }) {
  const activeBird = bird || lastBird
  const isVisible = Boolean(bird)

  // la animacion de entrada se repite solo cuando aparece una ave, no cada vez que se actualiza la misma
  const code = isVisible ? bird.codigo_clase : null
  const [entry, setEntry] = useState({ code: null, key: 0, held: false, arriveAt: 0, sequenceId: null })
  if (entry.code !== code) {
    // swap marca la ficha que entra porque el desfile paso de una ave a otra, con menos movimiento entra con un fundido
    setEntry({ ...nextEntry(entry, code, sequence), swap: parade && entry.code !== null && code !== null })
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

  const emptyShown = showsEmptyMessage({ visible: isVisible, held, swap: entry.swap })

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
    // el paisaje de la foto es decorativo, el navegador lo puede reiniciar, por ejemplo al encenderse o apagarse el
    // desfile, y eso no debe dar por terminada la escritura
    function onCancel(event) {
      if (event && event.target instanceof Element && event.target.closest('.landscape')) {
        return
      }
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
      <Landscape />
      <div className={`panel-empty ${emptyShown ? 'is-visible' : 'is-hidden'}`} aria-hidden={!emptyShown}>
        <p className="panel-empty-title">{EMPTY_TITLE}</p>
        <p className="panel-empty-text">{EMPTY_TEXT}</p>
      </div>
      <aside
      key={entry.key}
      ref={asideRef}
      className={`bird-panel ${isVisible ? 'is-visible' : 'is-hidden'}${held ? ' is-held' : ''}${phase >= 1 ? ' is-typed' : ''}${phase >= 2 ? ' is-calm' : ''}${entry.swap ? ' is-swap' : ''}${leaving ? ' is-leaving' : ''}`}
      style={{ ...animationVariables(), ...paradeVariables() }}
      aria-hidden={!isVisible || held}
    >
      {activeBird && (
        <div className="kid-card">
          {typed('nombre', 'h1', 'kid-name')}

          <figure className="kid-photo">
            <div className="kid-frame">
              <Landscape />
              {activeBird.miniatura ? (
                <img className="bird-thumbnail" src={activeBird.miniatura} alt={activeBird.nombre_comun} />
              ) : (
                <div className="thumbnail-placeholder">Sin miniatura</div>
              )}
            </div>
            <figcaption className="kid-bubble">
              <svg viewBox="0 0 24 24" aria-hidden="true">
                <circle cx="10" cy="10" r="6" fill="#00b6dd" stroke="#272626" strokeWidth="2.4" />
                <path d="M14.5 14.5L20 20" stroke="#272626" strokeWidth="3" strokeLinecap="round" />
              </svg>
              <span>{PHOTO_CAPTION}</span>
            </figcaption>
          </figure>

          <div className="kid-facts">
            <div className="kid-fact kid-food">
              <span className="kid-icon">
                <FoodIcon />
              </span>
              <div>
                {typed('alimentacion_etiqueta', 'h3')}
                {typed('alimentacion', 'p')}
              </div>
            </div>
            <div className="kid-fact kid-home">
              <span className="kid-icon">
                <NestIcon />
              </span>
              <div>
                {typed('habitat_etiqueta', 'h3')}
                {typed('habitat', 'p')}
              </div>
            </div>
            <div className="kid-fact kid-status">
              <span className="kid-icon">
                <ShieldIcon />
              </span>
              <div>
                {typed('estado_etiqueta', 'h3')}
                {typed('estado', 'p')}
              </div>
            </div>
          </div>

          <section className="kid-fun">
            <StarIcon />
            {typed('descripcion_etiqueta', 'h3')}
            {typed('descripcion', 'p')}
          </section>

          {typed('cientifico', 'p', 'kid-sci')}
        </div>
      )}
      </aside>
    </>
  )
}

export default BirdModal
