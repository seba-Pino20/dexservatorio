export const DEMO_SPECIES = [
  {
    codigo_clase: 'cisne_de_cuello_negro',
    nombre_comun: 'Cisne de Cuello Negro',
    nombre_cientifico: 'Cygnus melancoryphus',
    familia: 'Anatidae',
    estado_conservacion: 'Preocupación Menor (LC)',
    alimentacion: 'Herbívoro (luchecillo y algas)',
    habitat: 'Lagunas, humedales y estuarios',
    descripcion: 'Ave acuática de cuerpo blanco con cabeza y cuello negros. Tiene el pico gris con una carúncula roja en la base. Es una de las aves acuáticas más grandes de Sudamérica.',
    confianza: 0.92,
    miniatura: null,
  },
  {
    codigo_clase: 'tagua_comun',
    nombre_comun: 'Tagua Común',
    nombre_cientifico: 'Fulica armillata',
    familia: 'Rallidae',
    estado_conservacion: 'Preocupación Menor (LC)',
    alimentacion: 'Omnívoro (plantas y moluscos)',
    habitat: 'Aguas calmas con juncales y totorales',
    descripcion: 'Ave acuática de plumaje negro grisáceo. Tiene el pico amarillo con la base rojiza y una franja roja en las patas. Suele verse en grupos, nadando o caminando por la orilla.',
    confianza: 0.88,
    miniatura: null,
  },
  {
    codigo_clase: 'queltehue',
    nombre_comun: 'Queltehue o Treile',
    nombre_cientifico: 'Vanellus chilensis',
    familia: 'Charadriidae',
    estado_conservacion: 'Preocupación Menor (LC)',
    alimentacion: 'Insectos, lombrices y larvas',
    habitat: 'Riberas de humedal y praderas húmedas',
    descripcion: 'Ave de patas largas con un penacho en la nuca. Tiene la cara y el pecho negros, el dorso gris pardo y un espolón en las alas. Es muy ruidosa y avisa con fuertes gritos cuando algo se acerca.',
    confianza: 0.85,
    miniatura: null,
  },
  {
    codigo_clase: 'loica',
    nombre_comun: 'Loica',
    nombre_cientifico: 'Leistes loyca',
    familia: 'Icteridae',
    estado_conservacion: 'Preocupación Menor (LC)',
    alimentacion: 'Semillas, frutos e insectos',
    habitat: 'Matorrales ribereños y pastizales',
    descripcion: 'Ave mediana de plumaje pardo oscuro con un pecho rojo intenso, más vivo en el macho. Tiene el pico fino y puntiagudo. Su canto es melodioso y suele cantar posada en un poste o en una rama.',
    confianza: 0.9,
    miniatura: null,
  },
  {
    codigo_clase: 'martin_pescador',
    nombre_comun: 'Martín Pescador Grande',
    nombre_cientifico: 'Megaceryle torquata',
    familia: 'Alcedinidae',
    estado_conservacion: 'Preocupación Menor (LC)',
    alimentacion: 'Peces, anfibios y crustáceos',
    habitat: 'Cursos de agua arbolados y esteros',
    descripcion: 'Ave grande de cabeza robusta y pico largo. Tiene el dorso gris azulado, un collar blanco y el vientre rojizo. Suele posarse en ramas junto al agua y se lanza en picada para pescar.',
    confianza: 0.84,
    miniatura: null,
  },
  {
    codigo_clase: 'chucao',
    nombre_comun: 'Chucao',
    nombre_cientifico: 'Scelorchilus rubecula',
    familia: 'Rhinocryptidae',
    estado_conservacion: 'Preocupación Menor (LC)',
    alimentacion: 'Insectos del suelo y bayas',
    habitat: 'Sotobosque denso y orillas húmedas',
    descripcion: 'Ave pequeña y redondeada, de unos 19 cm. Tiene la garganta y el pecho rufos (anaranjado rojizo) y el dorso café oliváceo. Se mueve cerca del suelo en el sotobosque y es más fácil de oír que de ver.',
    confianza: 0.87,
    miniatura: null,
  },
]

const DEMO_VIDEO = { ancho: 1280, alto: 720 }
const DEMO_CYCLE_SECONDS = 9
const DEMO_CONFIRM_SECONDS = 2
const DEMO_LOSING_SECONDS = 6
const DEMO_GONE_SECONDS = 6.5

// mensaje de seguimiento de mentira para ver el recuadro sin servidor, cada ciclo, 2 s analizando
// 4 s confirmada, medio segundo perdiendose y un rato sin ave
export function getDemoTracking(elapsedSeconds) {
  const cycle = Math.floor(elapsedSeconds / DEMO_CYCLE_SECONDS)
  const age = elapsedSeconds - cycle * DEMO_CYCLE_SECONDS
  const base = { ...DEMO_VIDEO, secuencia: Math.floor(elapsedSeconds * 10), pistas: [] }
  if (age >= DEMO_GONE_SECONDS) {
    return base
  }
  const x = 640 + 220 * Math.sin(elapsedSeconds * 0.5)
  const y = 360 + 60 * Math.cos(elapsedSeconds * 0.7)
  let estado = 'analizando'
  if (age >= DEMO_LOSING_SECONDS) {
    estado = 'perdiendo'
  } else if (age >= DEMO_CONFIRM_SECONDS) {
    estado = 'confirmada'
  }
  base.pistas.push({
    id: cycle + 1,
    estado,
    edad: age,
    visible: estado !== 'perdiendo',
    bbox: [x - 110, y - 70, x + 110, y + 70],
    // como en el servidor, la especie llega solo al confirmar, el recuadro se ve cuando la ficha es la del cisne
    clase: estado === 'analizando' ? null : DEMO_SPECIES[0].codigo_clase,
  })
  return base
}

// desfile de prueba sin servidor, con ?desfile=5 en la direccion se ven 5 aves a la vista a la vez, cada una con su
// pista confirmada, para revisar el modo desfile, sin el parametro, o fuera de 2 a 6, el modo demostracion es el de siempre
export function readDemoParade(search) {
  const value = Number(new URLSearchParams(search || '').get('desfile'))
  return Number.isInteger(value) && value >= 2 && value <= DEMO_SPECIES.length ? value : 0
}

const DEMO_PARADE = readDemoParade(typeof window === 'undefined' ? '' : window.location.search)

// count aves quietas en una grilla, con un vaiven leve, cada una se confirma a los 2 s como en el servidor
export function getDemoParadeTracking(elapsedSeconds, count) {
  const base = { ...DEMO_VIDEO, secuencia: Math.floor(elapsedSeconds * 10), pistas: [] }
  const columns = Math.ceil(count / 2)
  for (let i = 0; i < count; i += 1) {
    // entran de a una, medio segundo entre cada una
    const age = elapsedSeconds - i * 0.5
    if (age < 0) {
      continue
    }
    const confirmed = age >= DEMO_CONFIRM_SECONDS
    const x = (DEMO_VIDEO.ancho * (0.5 + (i % columns))) / columns + 30 * Math.sin(elapsedSeconds * 0.6 + i)
    const y = DEMO_VIDEO.alto * (i < columns ? 0.32 : 0.7) + 15 * Math.cos(elapsedSeconds * 0.8 + i)
    base.pistas.push({
      id: i + 1,
      estado: confirmed ? 'confirmada' : 'analizando',
      edad: age,
      visible: true,
      bbox: [x - 80, y - 55, x + 80, y + 55],
      clase: confirmed ? DEMO_SPECIES[i].codigo_clase : null,
    })
  }
  return base
}

// seguimiento de mentira que usa el recuadro, el de siempre o el del desfile de prueba
export function getDemoTrackingFor(elapsedSeconds, paradeCount = DEMO_PARADE) {
  return paradeCount ? getDemoParadeTracking(elapsedSeconds, paradeCount) : getDemoTracking(elapsedSeconds)
}

export function isDemoMode(env = import.meta.env) {
  return String(env?.VITE_MODO_DEMO).toLowerCase() === 'true'
}

export function getDemoResponse(paradeCount = DEMO_PARADE) {
  return {
    rotation_seconds: 20,
    video_status: 'ok',
    fps_informativo: 25.0,
    aves: paradeCount ? DEMO_SPECIES.slice(0, paradeCount) : DEMO_SPECIES,
  }
}
