// logica pura de la conexion con el servidor y de la vigilancia del panel, sin react, para probarla con vitest
// los tiempos de red no usan el factor de camara lenta, el del panel vacio si, porque depende de las animaciones

import { TIME_SCALE } from './tiempo.js'

export const FETCH_TIMEOUT_MS = 2500 // maximo que espera cada pedido de /api/aves antes de darlo por fallido
export const OFFLINE_AFTER_MS = 5000 // sin una respuesta buena en este tiempo, aviso de sin conexion y panel sin aves
export const EMPTY_PANEL_LIMIT_MS = 10000 // si el panel pasa este tiempo sin ficha ni mensaje, vuelve solo al mensaje
export const PANEL_CHECK_MS = 1000 // cada cuanto se mira el panel

// estado de los pedidos, lastOkAt es la ultima respuesta buena, o el inicio, y busy marca un pedido en curso
export function createConnectionState(now) {
  return { lastOkAt: now, busy: false, offline: false }
}

// nunca hay dos pedidos a la vez, asi un pedido colgado no va ocupando mas conexiones del navegador
export function canStartRequest(state) {
  return !state.busy
}

export function requestStarted(state) {
  return { ...state, busy: true }
}

// recovered avisa que se salio de sin conexion, ahi se vuelven a abrir el video y el seguimiento
export function requestSucceeded(state, now) {
  return { lastOkAt: now, busy: false, offline: false, recovered: state.offline }
}

export function requestFailed(state) {
  return { ...state, busy: false, recovered: false }
}

// sin conexion se decide por tiempo y no por cantidad de errores, un pedido colgado tambien cuenta
export function checkOffline(state, now, limitMs = OFFLINE_AFTER_MS) {
  const offline = now - state.lastOkAt >= limitMs
  if (offline === state.offline) {
    return state
  }
  return { ...state, offline, recovered: false }
}

// fetch con tiempo maximo, si no responde a tiempo se cancela y cuenta como falla
export async function fetchWithTimeout(url, timeoutMs = FETCH_TIMEOUT_MS, fetchImpl = fetch) {
  const controller = new AbortController()
  const timerId = setTimeout(() => controller.abort(), timeoutMs)
  try {
    const response = await fetchImpl(url, { cache: 'no-store', signal: controller.signal })
    if (!response.ok) {
      throw new Error(`HTTP ${response.status}`)
    }
    return await response.json()
  } finally {
    clearTimeout(timerId)
  }
}

// vigilancia del panel, blankSince es desde cuando no se ve ni la ficha ni el mensaje sin aves
export function watchPanel(blankSince, shown, now) {
  if (shown) {
    return null
  }
  return blankSince === null ? now : blankSince
}

export function panelBlankTooLong(blankSince, now, scale = TIME_SCALE, limitMs = EMPTY_PANEL_LIMIT_MS) {
  return blankSince !== null && now - blankSince >= limitMs * scale
}

// el panel se ve si la ficha o el mensaje sin aves estan a mas de la mitad de opacidad
export function panelIsShowing(root, styleOf = (el) => getComputedStyle(el)) {
  if (!root) {
    return true
  }
  return ['.bird-panel', '.panel-empty'].some((selector) => {
    const element = root.querySelector(selector)
    return Boolean(element) && Number(styleOf(element).opacity) >= 0.5
  })
}
