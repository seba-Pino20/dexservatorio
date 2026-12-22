// dibujos de la ficha, iconos propios en svg y el paisaje que pasa detras, son solo adorno y se ocultan a los
// lectores de pantalla, cada dato ya tiene su pregunta escrita, asi nada depende solo del dibujo o del color

// contornos en el gris casi negro del parque, los rellenos se acercan a su paleta y guardan algo de color propio
const LINE = '#272626'

// nubes, cerros y arboles en tres capas que se mueven a distinta velocidad, la animacion esta en index.css y se
// apaga con prefers-reduced-motion
export function Landscape() {
  return (
    <div className="landscape" aria-hidden="true">
      <div className="landscape-layer landscape-clouds" />
      <div className="landscape-layer landscape-hills" />
      <div className="landscape-layer landscape-trees" />
    </div>
  )
}

// plato con un pescado y una hoja, que come
export function FoodIcon() {
  return (
    <svg viewBox="0 0 40 40" aria-hidden="true">
      <ellipse cx="20" cy="25" rx="16" ry="7" fill="#ffffff" stroke={LINE} strokeWidth="2.2" />
      <ellipse cx="20" cy="24" rx="11" ry="4" fill="#ffe9a8" />
      <path d="M11 21c3-5 9-6 13-3l4-3v8l-4-3c-4 3-10 2-13 1z" fill="#ff7a59" stroke={LINE} strokeWidth="1.8" strokeLinejoin="round" />
      <circle cx="15" cy="19.5" r="1.1" fill={LINE} />
      <path d="M27 9c5 0 7 3 7 6-4 1-8-1-7-6z" fill="#61ce70" stroke={LINE} strokeWidth="1.8" strokeLinejoin="round" />
    </svg>
  )
}

// nido con dos huevos, donde vive
export function NestIcon() {
  return (
    <svg viewBox="0 0 40 40" aria-hidden="true">
      <ellipse cx="15.5" cy="18" rx="4.6" ry="5.8" fill="#fff8e1" stroke={LINE} strokeWidth="2" />
      <ellipse cx="24.5" cy="18" rx="4.6" ry="5.8" fill="#c5e8f7" stroke={LINE} strokeWidth="2" />
      <path d="M4 21h32c-1.5 8-8 12-16 12S5.5 29 4 21z" fill="#b5793d" stroke={LINE} strokeWidth="2.2" strokeLinejoin="round" />
      <path d="M9 25l5 4M17 24.5l5 5M25 24.5l5 4" stroke="#f1c27d" strokeWidth="2" strokeLinecap="round" />
    </svg>
  )
}

// escudo con un corazon, como esta
export function ShieldIcon() {
  return (
    <svg viewBox="0 0 40 40" aria-hidden="true">
      <path d="M20 4l13 5v10c0 9-6 15-13 17C13 34 7 28 7 19V9z" fill="#005994" stroke={LINE} strokeWidth="2.2" strokeLinejoin="round" />
      <path
        d="M20 28s-7-4.5-7-9a3.6 3.6 0 0 1 7-1.3A3.6 3.6 0 0 1 27 19c0 4.5-7 9-7 9z"
        fill="#ffffff"
        stroke={LINE}
        strokeWidth="1.6"
        strokeLinejoin="round"
      />
    </svg>
  )
}

// estrella sonriente, dato curioso
export function StarIcon() {
  return (
    <svg className="kid-star" viewBox="0 0 40 40" aria-hidden="true">
      <path
        d="M20 3l5 10.5 11.5 1.6-8.3 8 2 11.4L20 29l-10.2 5.5 2-11.4-8.3-8L15 13.5z"
        fill="#ffffff"
        stroke={LINE}
        strokeWidth="2.2"
        strokeLinejoin="round"
      />
      <circle cx="16.5" cy="19" r="1.4" fill={LINE} />
      <circle cx="23.5" cy="19" r="1.4" fill={LINE} />
      <path d="M16.5 23c2 2 5 2 7 0" fill="none" stroke={LINE} strokeWidth="1.8" strokeLinecap="round" />
    </svg>
  )
}
