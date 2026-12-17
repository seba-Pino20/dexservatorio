// estado del carrusel de fichas, son funciones puras que no usan react ni el reloj
export function createCarouselState() {
  return {
    birds: [],
    selectedCode: null,
    lastBird: null,
  }
}

// la ficha de la especie elegida, si ya no esta en la lista usa la primera
function buildBirdEntry(birds, selectedCode) {
  if (!selectedCode || birds.length === 0) {
    return null
  }
  return birds.find((item) => item.codigo_clase === selectedCode) || birds[0]
}

// si la especie elegida salio de la lista, sigue la siguiente de la lista anterior que todavia este
function pickReplacementCode(previousBirds, previousCode, nextBirds) {
  if (!previousCode || previousBirds.length === 0) {
    return nextBirds[0].codigo_clase
  }

  const previousIndex = previousBirds.findIndex(
    (bird) => bird.codigo_clase === previousCode,
  )
  if (previousIndex === -1) {
    return nextBirds[0].codigo_clase
  }

  const nextCodes = new Set(nextBirds.map((bird) => bird.codigo_clase))
  for (let offset = 1; offset <= previousBirds.length; offset += 1) {
    const candidate =
      previousBirds[(previousIndex + offset) % previousBirds.length]
    if (nextCodes.has(candidate.codigo_clase)) {
      return candidate.codigo_clase
    }
  }

  return nextBirds[0].codigo_clase
}

// actualiza la lista con lo que llega de /api/aves, la especie elegida se mantiene mientras siga en la lista
export function updateBirdList(state, nextBirds) {
  const birds = Array.isArray(nextBirds)
    ? nextBirds.filter((bird) => bird && bird.codigo_clase)
    : []

  if (birds.length === 0) {
    if (state.birds.length === 0 && state.selectedCode === null) {
      return state
    }
    return {
      birds: [],
      selectedCode: null,
      lastBird: state.lastBird,
    }
  }

  const stillPresent = birds.some(
    (bird) => bird.codigo_clase === state.selectedCode,
  )
  const selectedCode = stillPresent
    ? state.selectedCode
    : pickReplacementCode(state.birds, state.selectedCode, birds)

  return {
    birds,
    selectedCode,
    lastBird: buildBirdEntry(birds, selectedCode),
  }
}

// pasa a la siguiente especie, con una sola ave no cambia nada para que la ficha no parpadee
export function selectNextBird(state) {
  const { birds, selectedCode } = state
  if (!Array.isArray(birds) || birds.length === 0) {
    return selectedCode === null ? state : { ...state, selectedCode: null }
  }

  // con una sola ave se devuelve el mismo estado para no re-renderizar ni parpadear
  if (birds.length === 1) {
    const onlyCode = birds[0].codigo_clase
    return selectedCode === onlyCode
      ? state
      : {
          ...state,
          selectedCode: onlyCode,
          lastBird: buildBirdEntry(birds, onlyCode),
        }
  }

  const currentIndex = birds.findIndex(
    (bird) => bird.codigo_clase === selectedCode,
  )
  const nextIndex = currentIndex === -1 ? 0 : (currentIndex + 1) % birds.length
  const nextCode = birds[nextIndex].codigo_clase
  return {
    ...state,
    selectedCode: nextCode,
    lastBird: buildBirdEntry(birds, nextCode),
  }
}

// la ficha que se muestra, o nada si no hay aves
export function getSelectedBird(state) {
  if (!state || !state.selectedCode || state.birds.length === 0) {
    return null
  }
  return buildBirdEntry(state.birds, state.selectedCode)
}

export function startCarouselTimer(onTick, rotationSeconds) {
  if (typeof rotationSeconds !== 'number' || rotationSeconds <= 0) {
    return () => {}
  }

  const intervalId = setInterval(onTick, rotationSeconds * 1000)
  return () => clearInterval(intervalId)
}
