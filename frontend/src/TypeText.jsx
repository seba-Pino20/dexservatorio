import { memo } from 'react'
import { prefersReducedMotion } from './ficha.js'
import { splitForTyping } from './escritura.js'

// texto que se escribe letra por letra, react lo dibuja una sola vez, con todas las letras en su lugar pero
// invisibles, y es el CSS el que las va mostrando, cada letra tiene su retraso, asi no hay un render por letra
// el texto ocupa su espacio desde el inicio y la ficha no cambia de alto ni salta mientras se escribe
// para un lector de pantalla se deja el texto completo en un elemento oculto y las letras sueltas se esconden
// la memoria evita que se vuelva a dibujar cuando la ficha se actualiza con los mismos datos
function TypeText({ as: Tag = 'span', className, text, start, msPerChar, hold }) {
  if (prefersReducedMotion()) {
    return <Tag className={className}>{text}</Tag>
  }

  const { parts, length } = splitForTyping(text)
  const style = {
    '--start': `${start}ms`,
    '--ms': `${msPerChar}ms`,
    '--hold': `${hold}ms`,
  }

  function charElement({ ch, i }) {
    const last = i === length - 1 ? ' tw-last' : ''
    return (
      <span key={i} className={`tw-char${last}`} style={{ '--i': i }}>
        {ch}
      </span>
    )
  }

  return (
    <Tag className={className} style={style}>
      <span className="sr-only">{text}</span>
      <span className="tw-visual" aria-hidden="true">
        {parts.map((part) =>
          part.space ? (
            charElement(part)
          ) : (
            <span key={part.chars[0].i} className="tw-word">
              {part.chars.map(charElement)}
            </span>
          ),
        )}
      </span>
    </Tag>
  )
}

export default memo(TypeText)
