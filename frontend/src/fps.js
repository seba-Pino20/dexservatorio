// contador de cuadros por segundo del detector en el servidor, el dato llega en /api/aves como fps_informativo

// sin dato, o con la camara caida, se muestra una raya en vez de un numero
export function formatFps(value) {
  if (typeof value !== 'number' || !Number.isFinite(value) || value <= 0) {
    return 'FPS --'
  }
  return `FPS ${value.toFixed(1).replace('.', ',')}`
}

// visible por defecto, con ?fps=0 en la direccion parte oculto
export function initialFpsVisible(search = '') {
  return new URLSearchParams(search).get('fps') !== '0'
}

// la tecla f, sin ctrl, alt ni meta, oculta o muestra el contador
export function isFpsToggleKey(event) {
  if (!event || event.ctrlKey || event.altKey || event.metaKey || event.repeat) {
    return false
  }
  return event.key === 'f' || event.key === 'F'
}
