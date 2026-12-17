// factor de camara lenta para revisar las animaciones de la confirmacion, se activa con un parametro en la
// direccion de la pagina, por ejemplo http://127.0.0.1:8000/?lento=4 deja la secuencia 4 veces mas lenta
// sin el parametro, o con un valor fuera de 1 a 20, el factor es 1 y todo corre a velocidad normal

export function readTimeScale(search) {
  const value = Number(new URLSearchParams(search || '').get('lento'))
  return Number.isFinite(value) && value >= 1 && value <= 20 ? value : 1
}

export const TIME_SCALE = readTimeScale(
  typeof window === 'undefined' ? '' : window.location.search,
)
