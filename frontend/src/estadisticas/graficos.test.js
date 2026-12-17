import { describe, expect, it } from 'vitest'
import {
  ZERO_MARK,
  axisTicks,
  cardTexts,
  columnBars,
  hourLabel,
  isEmpty,
  labelStep,
  niceMax,
  rowBars,
} from './graficos.js'

describe('niceMax', () => {
  it('redondea hacia arriba a 1, 2 o 5 por potencia de 10', () => {
    expect(niceMax(1)).toBe(1)
    expect(niceMax(3)).toBe(5)
    expect(niceMax(7)).toBe(10)
    expect(niceMax(22)).toBe(50)
    expect(niceMax(150)).toBe(200)
  })

  it('sin datos el maximo es 1 para no dividir por cero', () => {
    expect(niceMax(0)).toBe(1)
    expect(niceMax(-4)).toBe(1)
    expect(niceMax(Number.NaN)).toBe(1)
  })
})

describe('axisTicks', () => {
  it('marcas enteras desde cero hasta el maximo', () => {
    expect(axisTicks(22)).toEqual({ top: 30, ticks: [0, 10, 20, 30] })
    expect(axisTicks(3)).toEqual({ top: 3, ticks: [0, 1, 2, 3] })
    expect(axisTicks(40)).toEqual({ top: 40, ticks: [0, 10, 20, 30, 40] })
  })

  it('sin datos queda un eje de 0 a 1', () => {
    expect(axisTicks(0)).toEqual({ top: 1, ticks: [0, 1] })
  })
})

describe('columnBars', () => {
  it('una barra por valor, con alto proporcional al maximo del eje', () => {
    const { top, bars } = columnBars([5, 10], { width: 200, height: 100, gap: 0 })
    expect(top).toBe(10)
    expect(bars).toHaveLength(2)
    expect(bars[0]).toMatchObject({ x: 0, width: 100, height: 50, y: 50, zero: false })
    expect(bars[1]).toMatchObject({ x: 100, height: 100, y: 0 })
  })

  it('los dias sin avistamientos quedan como marca en cero y no se omiten', () => {
    const values = [0, 0, 4, 0]
    const { bars } = columnBars(values, { width: 400, height: 100 })
    expect(bars).toHaveLength(4)
    expect(bars[0]).toMatchObject({ zero: true, height: ZERO_MARK, y: 100 - ZERO_MARK, value: 0 })
    expect(bars[2].zero).toBe(false)
  })

  it('todo en cero no rompe el grafico', () => {
    const { bars } = columnBars(new Array(30).fill(0), { width: 300, height: 100 })
    expect(bars).toHaveLength(30)
    for (const bar of bars) {
      expect(Number.isFinite(bar.x)).toBe(true)
      expect(bar.height).toBe(ZERO_MARK)
    }
  })
})

describe('rowBars', () => {
  it('largo proporcional y fila por especie', () => {
    const { top, bars } = rowBars([20, 0, 10], { width: 500, rowHeight: 40, gap: 0.5 })
    expect(top).toBe(20)
    expect(bars).toHaveLength(3)
    expect(bars[0]).toMatchObject({ width: 500, height: 20, y: 10 })
    expect(bars[1]).toMatchObject({ width: ZERO_MARK, zero: true, y: 50 })
    expect(bars[2].width).toBe(250)
  })
})

describe('etiquetas', () => {
  it('salta etiquetas para que no se encimen', () => {
    expect(labelStep(24, 12)).toBe(2)
    expect(labelStep(30, 10)).toBe(3)
    expect(labelStep(6, 10)).toBe(1)
    expect(labelStep(0, 10)).toBe(1)
  })

  it('hora con dos digitos', () => {
    expect(hourLabel(0)).toBe('00:00')
    expect(hourLabel(9)).toBe('09:00')
    expect(hourLabel(23)).toBe('23:00')
  })
})

describe('tarjetas', () => {
  it('sin avistamientos muestra el estado vacio', () => {
    const data = { total: 0, especies_distintas: 0, especies_en_catalogo: 6, mas_vista: null, ultimo: null }
    expect(isEmpty(data)).toBe(true)
    expect(isEmpty(null)).toBe(true)
    expect(cardTexts(data)).toEqual({ total: '0', especies: '0 de 6', masVista: '—', ultimo: '—' })
  })

  it('con datos arma el texto de cada tarjeta', () => {
    const data = {
      total: 82,
      especies_distintas: 6,
      especies_en_catalogo: 6,
      mas_vista: { nombre: 'Cisne de cuello negro', cantidad: 22 },
      ultimo: { especie: 'Chucao', fecha: '02-12-2026', hora: '20:49:29' },
    }
    expect(isEmpty(data)).toBe(false)
    expect(cardTexts(data)).toEqual({
      total: '82',
      especies: '6 de 6',
      masVista: 'Cisne de cuello negro (22)',
      ultimo: '02-12-2026 20:49:29',
    })
  })
})
