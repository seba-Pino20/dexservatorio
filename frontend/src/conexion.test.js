import { afterEach, describe, expect, it, vi } from 'vitest'
import {
  EMPTY_PANEL_LIMIT_MS,
  FETCH_TIMEOUT_MS,
  OFFLINE_AFTER_MS,
  PANEL_CHECK_MS,
  canStartRequest,
  checkOffline,
  createConnectionState,
  fetchWithTimeout,
  panelBlankTooLong,
  panelIsShowing,
  requestFailed,
  requestStarted,
  requestSucceeded,
  watchPanel,
} from './conexion.js'

describe('tiempos de la conexion', () => {
  it('quedan agrupados con los valores acordados', () => {
    expect(FETCH_TIMEOUT_MS).toBe(2500)
    expect(OFFLINE_AFTER_MS).toBe(5000)
    expect(EMPTY_PANEL_LIMIT_MS).toBe(10000)
    expect(PANEL_CHECK_MS).toBe(1000)
  })

  it('el tiempo maximo de un pedido es menor que el limite para avisar sin conexion', () => {
    expect(FETCH_TIMEOUT_MS).toBeLessThan(OFFLINE_AFTER_MS)
  })
})

describe('tiempo maximo de cada pedido', () => {
  afterEach(() => {
    vi.useRealTimers()
  })

  it('devuelve los datos si el servidor responde a tiempo', async () => {
    const fakeFetch = vi.fn(async () => ({ ok: true, json: async () => ({ aves: [] }) }))
    await expect(fetchWithTimeout('/api/aves', 2500, fakeFetch)).resolves.toEqual({ aves: [] })
    expect(fakeFetch.mock.calls[0][1].cache).toBe('no-store')
  })

  it('cancela un pedido colgado al cumplirse el tiempo maximo', async () => {
    vi.useFakeTimers()
    // un servidor que acepta la conexion y nunca responde, solo termina si se cancela el pedido
    const hangingFetch = (url, options) =>
      new Promise((resolve, reject) => {
        options.signal.addEventListener('abort', () => reject(new Error('cancelado')))
      })
    const result = fetchWithTimeout('/api/aves', 2500, hangingFetch)
    const check = expect(result).rejects.toThrow('cancelado')
    await vi.advanceTimersByTimeAsync(2499)
    await vi.advanceTimersByTimeAsync(1)
    await check
  })

  it('una respuesta con error del servidor cuenta como falla', async () => {
    const fakeFetch = async () => ({ ok: false, status: 503, json: async () => ({}) })
    await expect(fetchWithTimeout('/api/aves', 2500, fakeFetch)).rejects.toThrow('HTTP 503')
  })
})

describe('un pedido a la vez', () => {
  it('no empieza otro mientras uno sigue en curso', () => {
    const state = requestStarted(createConnectionState(0))
    expect(canStartRequest(state)).toBe(false)
    expect(canStartRequest(requestFailed(state))).toBe(true)
    expect(canStartRequest(requestSucceeded(state, 100))).toBe(true)
  })
})

describe('aviso de sin conexion por tiempo', () => {
  it('no avisa antes del limite y si al cumplirlo', () => {
    let state = createConnectionState(0)
    state = requestFailed(requestStarted(state))
    expect(checkOffline(state, 4999).offline).toBe(false)
    expect(checkOffline(state, 5000).offline).toBe(true)
  })

  it('un pedido colgado tambien cuenta, aunque todavia no haya fallado', () => {
    const state = requestStarted(createConnectionState(0))
    expect(checkOffline(state, 5000).offline).toBe(true)
  })

  it('las respuestas buenas reinician la cuenta', () => {
    let state = createConnectionState(0)
    state = requestSucceeded(requestStarted(state), 4000)
    expect(checkOffline(state, 8999).offline).toBe(false)
    expect(checkOffline(state, 9000).offline).toBe(true)
  })

  it('devuelve el mismo estado si no cambia, asi no se redibuja en cada vuelta', () => {
    const state = createConnectionState(0)
    expect(checkOffline(state, 1000)).toBe(state)
  })

  it('al volver una respuesta despues de sin conexion marca la recuperacion, para reabrir video y seguimiento', () => {
    const offline = checkOffline(requestStarted(createConnectionState(0)), 6000)
    const back = requestSucceeded(offline, 7000)
    expect(back.offline).toBe(false)
    expect(back.recovered).toBe(true)
    expect(requestSucceeded(requestStarted(back), 8000).recovered).toBe(false)
  })

  it('una falla suelta, dentro del limite, no marca recuperacion al volver', () => {
    const state = requestFailed(requestStarted(createConnectionState(0)))
    expect(requestSucceeded(requestStarted(state), 2000).recovered).toBe(false)
  })
})

describe('vigilancia del panel vacio', () => {
  it('cuenta desde el primer momento sin ficha ni mensaje y se reinicia cuando algo se ve', () => {
    let since = watchPanel(null, false, 1000)
    expect(since).toBe(1000)
    since = watchPanel(since, false, 5000)
    expect(since).toBe(1000)
    expect(watchPanel(since, true, 6000)).toBe(null)
  })

  it('actua recien a los 10 s', () => {
    expect(panelBlankTooLong(null, 50000, 1)).toBe(false)
    expect(panelBlankTooLong(1000, 10999, 1)).toBe(false)
    expect(panelBlankTooLong(1000, 11000, 1)).toBe(true)
  })

  it('respeta la camara lenta, con lento=4 espera 40 s', () => {
    expect(panelBlankTooLong(0, 39999, 4)).toBe(false)
    expect(panelBlankTooLong(0, 40000, 4)).toBe(true)
  })
})

describe('que se considera panel a la vista', () => {
  function fakeRoot(opacities) {
    const elements = {
      '.bird-panel': opacities.panel === undefined ? null : { opacity: opacities.panel },
      '.panel-empty': opacities.empty === undefined ? null : { opacity: opacities.empty },
    }
    return { querySelector: (selector) => elements[selector] }
  }
  const styleOf = (element) => ({ opacity: String(element.opacity) })

  it('la ficha o el mensaje a la vista cuentan', () => {
    expect(panelIsShowing(fakeRoot({ panel: 1, empty: 0 }), styleOf)).toBe(true)
    expect(panelIsShowing(fakeRoot({ panel: 0, empty: 1 }), styleOf)).toBe(true)
  })

  it('los dos ocultos es panel vacio', () => {
    expect(panelIsShowing(fakeRoot({ panel: 0, empty: 0 }), styleOf)).toBe(false)
    expect(panelIsShowing(fakeRoot({ panel: 0.3, empty: 0.2 }), styleOf)).toBe(false)
  })

  it('sin panel montado no se actua', () => {
    expect(panelIsShowing(null, styleOf)).toBe(true)
  })
})
