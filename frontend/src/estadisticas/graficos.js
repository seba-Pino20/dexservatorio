// calculos de los graficos de la pagina de estadisticas, sin react, para probarlos con vitest
// los graficos son svg propios, sin librerias de graficos

// alto de la marca de un dia o una hora sin avistamientos, asi se ve el cero y no queda un hueco
export const ZERO_MARK = 3

// maximo del eje, redondeado hacia arriba a 1, 2 o 5 por una potencia de 10, nunca menos de 1
export function niceMax(value) {
  if (!(value > 0)) {
    return 1
  }
  const power = 10 ** Math.floor(Math.log10(value))
  for (const factor of [1, 2, 5, 10]) {
    if (value <= factor * power) {
      return factor * power
    }
  }
  return 10 * power
}

// marcas del eje, de cero al maximo, en numeros enteros porque se cuentan avistamientos
// el maximo es un multiplo del paso, asi la ultima linea siempre tiene su numero
export function axisTicks(max, count = 4) {
  const step = Math.max(1, niceMax(max / count))
  const top = Math.max(step, Math.ceil(max / step) * step)
  const ticks = []
  for (let value = 0; value <= top + 1e-9; value += step) {
    ticks.push(Math.round(value))
  }
  return { top, ticks }
}

// barras verticales, una por valor, repartidas en el ancho y con su alto segun el maximo del eje
export function columnBars(values, { width, height, gap = 0.25 }) {
  const { top, ticks } = axisTicks(Math.max(0, ...values))
  const slot = values.length ? width / values.length : 0
  const barWidth = slot * (1 - gap)
  const bars = values.map((value, index) => {
    const zero = !(value > 0)
    const barHeight = zero ? ZERO_MARK : (value / top) * height
    return {
      x: index * slot + (slot - barWidth) / 2,
      y: height - barHeight,
      width: barWidth,
      height: barHeight,
      value,
      zero,
    }
  })
  return { top, ticks, bars }
}

// barras horizontales, una por fila, con su largo segun el maximo del eje
export function rowBars(values, { width, rowHeight, gap = 0.3 }) {
  const { top, ticks } = axisTicks(Math.max(0, ...values))
  const barHeight = rowHeight * (1 - gap)
  const bars = values.map((value, index) => {
    const zero = !(value > 0)
    return {
      x: 0,
      y: index * rowHeight + (rowHeight - barHeight) / 2,
      width: zero ? ZERO_MARK : (value / top) * width,
      height: barHeight,
      value,
      zero,
    }
  })
  return { top, ticks, bars }
}

// cada cuantas etiquetas se muestra una, para que no se encimen
export function labelStep(count, maxLabels) {
  return Math.max(1, Math.ceil(count / Math.max(1, maxLabels)))
}

export function hourLabel(hour) {
  return `${String(hour).padStart(2, '0')}:00`
}

export function isEmpty(data) {
  return !data || !(data.total > 0)
}

// texto corto de cada tarjeta, sin datos queda un guion
export function cardTexts(data) {
  if (isEmpty(data)) {
    return { total: '0', especies: `0 de ${data?.especies_en_catalogo ?? 0}`, masVista: '—', ultimo: '—' }
  }
  return {
    total: data.total.toLocaleString('es-CL'),
    especies: `${data.especies_distintas} de ${data.especies_en_catalogo}`,
    masVista: data.mas_vista ? `${data.mas_vista.nombre} (${data.mas_vista.cantidad})` : '—',
    ultimo: data.ultimo ? `${data.ultimo.fecha} ${data.ultimo.hora}` : '—',
  }
}
