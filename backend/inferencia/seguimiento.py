import math
from collections import Counter, deque
from dataclasses import dataclass, field

from config import settings

# estados de una pista
ANALYZING = "analizando"
CONFIRMED = "confirmada"
LOSING = "perdiendo"


@dataclass
class Track:
    id: int
    bbox: tuple  # ultimo recuadro visto
    first_seen: float
    last_seen: float
    last_class: str  # nombre que el modelo le dio en el ultimo cuadro
    frame_confidence: float  # confianza del ultimo cuadro en que se vio
    state: str = ANALYZING
    visible: bool = True  # se vio en el ultimo cuadro
    codigo_clase: str | None = None  # solo existe cuando la pista se confirma
    confidence: float = 0.0  # promedio de los cuadros de la especie ganadora
    since: float = 0.0  # momento en que se confirmo
    thumbnail: bytes | None = None  # lo completa quien procesa los cuadros
    thumbnail_confidence: float = 0.0  # confianza del cuadro del que salio la miniatura
    velocity: tuple = (0.0, 0.0)  # pixeles por segundo, para predecir donde estara
    votes: deque = field(default_factory=deque)  # momento, clase, de los ultimos segundos
    totals: dict = field(default_factory=dict)  # clase -> [cuadros, suma de confianzas] de toda la pista


def iou(a, b):
    x1, y1, x2, y2 = max(a[0], b[0]), max(a[1], b[1]), min(a[2], b[2]), min(a[3], b[3])
    inter = max(0, x2 - x1) * max(0, y2 - y1)
    union = (a[2] - a[0]) * (a[3] - a[1]) + (b[2] - b[0]) * (b[3] - b[1]) - inter
    return inter / union if union > 0 else 0.0


def center(bbox):
    return (bbox[0] + bbox[2]) / 2, (bbox[1] + bbox[3]) / 2


def one_per_species(tracks):
    # varias aves de la misma especie cuentan como una en la lista, se queda la que se ve y, entre
    # esas, la que se confirmo primero, para que la ficha y la miniatura no salten de una a otra
    # el orden de la lista es el de la primera pista confirmada de cada especie
    chosen = {}
    first_since = {}
    for track in tracks:
        code = track.codigo_clase
        first_since[code] = min(first_since.get(code, track.since), track.since)
        current = chosen.get(code)
        if current is None or (track.visible, -track.since) > (current.visible, -current.since):
            chosen[code] = track
    return sorted(chosen.values(), key=lambda track: first_since[track.codigo_clase])


class Tracker:
    # sigue a cada ave por su posicion y no por su nombre, si el modelo alterna la especie de una misma
    # ave, la pista no se parte, la especie se decide por mayoria dentro de la ventana de confirmacion
    def __init__(self, confirm_seconds=settings.TRACK_CONFIRM_SECONDS, gap_seconds=settings.TRACK_GAP_SECONDS,
                 hold_seconds=settings.DETECTION_HOLD_SECONDS, dominance=settings.TRACK_SPECIES_DOMINANCE,
                 min_iou=settings.TRACK_MIN_IOU, min_iou_other=settings.TRACK_MIN_IOU_OTHER_SPECIES,
                 max_center_distance=settings.TRACK_MAX_CENTER_DISTANCE):
        self._confirm_seconds = confirm_seconds
        self._gap_seconds = gap_seconds
        self._hold_seconds = hold_seconds
        self._dominance = dominance
        self._min_iou = min_iou
        self._min_iou_other = min_iou_other
        self._max_center_distance = max_center_distance
        self._tracks = []
        self._next_id = 1

    def tracks(self):
        return list(self._tracks)

    def confirmed(self):
        # solo las pistas ya confirmadas, en el orden en que se confirmaron para que la lista no se reordene
        return sorted((t for t in self._tracks if t.state != ANALYZING), key=lambda t: t.since)

    def _limit(self, track):
        # cuanto tiempo sin verse aguanta una pista, poco si aun no se confirma, la retencion si ya se confirmo
        return self._gap_seconds if track.state == ANALYZING else self._hold_seconds

    def update(self, detections, now):
        # primero se descartan las pistas que ya pasaron su tiempo, asi una ave que vuelve tarde es una pista nueva
        self._tracks = [track for track in self._tracks if now - track.last_seen <= self._limit(track)]
        matches = self._match(detections, now)
        matched_tracks = set()
        matched_detections = set()
        for track, detection in matches:
            self._apply(track, detection, now)
            matched_tracks.add(track.id)
            matched_detections.add(id(detection))

        for track in self._tracks:
            if track.id not in matched_tracks:
                track.visible = False
                if track.state == CONFIRMED:
                    track.state = LOSING

        for detection in detections:
            if id(detection) not in matched_detections:
                self._start(detection, now)

        for track in self._tracks:
            if track.state == ANALYZING and track.visible:
                self._try_confirm(track, now)
        return self.tracks()

    # --- asociacion ---

    def _predicted(self, track, now):
        # se mueve el recuadro con la velocidad, pero solo por un hueco corto para no irse lejos
        dt = max(0.0, min(now - track.last_seen, self._gap_seconds))
        dx, dy = track.velocity[0] * dt, track.velocity[1] * dt
        x1, y1, x2, y2 = track.bbox
        return (x1 + dx, y1 + dy, x2 + dx, y2 + dy)

    def _match(self, detections, now):
        predicted = {track.id: self._predicted(track, now) for track in self._tracks}
        pairs = []
        for track in self._tracks:
            for detection in detections:
                value = iou(predicted[track.id], detection.bbox)
                needed = self._min_iou if detection.codigo_clase == track.last_class else self._min_iou_other
                if value >= needed:
                    pairs.append((value, track, detection))
        pairs.sort(key=lambda item: item[0], reverse=True)

        matches = []
        used_tracks, used_detections = set(), set()
        for _, track, detection in pairs:
            if track.id in used_tracks or id(detection) in used_detections:
                continue
            used_tracks.add(track.id)
            used_detections.add(id(detection))
            matches.append((track, detection))

        # respaldo, sin recuadros que se toquen, se junta por cercania de centros y solo con el mismo nombre
        close = []
        for track in self._tracks:
            if track.id in used_tracks:
                continue
            cx, cy = center(predicted[track.id])
            x1, y1, x2, y2 = track.bbox
            reach = self._max_center_distance * math.hypot(x2 - x1, y2 - y1)
            for detection in detections:
                if id(detection) in used_detections or detection.codigo_clase != track.last_class:
                    continue
                dx, dy = center(detection.bbox)
                distance = math.hypot(dx - cx, dy - cy)
                if distance <= reach:
                    close.append((distance, track, detection))
        close.sort(key=lambda item: item[0])
        for _, track, detection in close:
            if track.id in used_tracks or id(detection) in used_detections:
                continue
            used_tracks.add(track.id)
            used_detections.add(id(detection))
            matches.append((track, detection))
        return matches

    # --- vida de una pista ---

    def _start(self, detection, now):
        track = Track(self._next_id, tuple(detection.bbox), now, now, detection.codigo_clase, detection.confidence)
        self._next_id += 1
        self._vote(track, detection, now)
        self._tracks.append(track)

    def _apply(self, track, detection, now):
        dt = now - track.last_seen
        if dt > 0:
            old_x, old_y = center(track.bbox)
            new_x, new_y = center(detection.bbox)
            # se suaviza para que un salto del recuadro no dispare la prediccion
            track.velocity = (0.5 * track.velocity[0] + 0.5 * (new_x - old_x) / dt,
                              0.5 * track.velocity[1] + 0.5 * (new_y - old_y) / dt)
        track.bbox = tuple(detection.bbox)
        track.last_seen = now
        track.last_class = detection.codigo_clase
        track.frame_confidence = detection.confidence
        track.visible = True
        if track.state == LOSING:
            track.state = CONFIRMED
        self._vote(track, detection, now)

    def _vote(self, track, detection, now):
        track.votes.append((now, detection.codigo_clase))
        while track.votes and now - track.votes[0][0] > self._confirm_seconds:
            track.votes.popleft()
        total = track.totals.setdefault(detection.codigo_clase, [0, 0.0])
        total[0] += 1
        total[1] += detection.confidence
        if track.codigo_clase is not None:
            track.confidence = self._average(track, track.codigo_clase)

    @staticmethod
    def _average(track, codigo_clase):
        count, total = track.totals[codigo_clase]
        return total / count

    def _try_confirm(self, track, now):
        if now - track.first_seen < self._confirm_seconds or not track.votes:
            return
        species, count = Counter(code for _, code in track.votes).most_common(1)[0]
        if count / len(track.votes) < self._dominance:
            return
        track.codigo_clase = species
        track.confidence = self._average(track, species)
        track.state = CONFIRMED
        track.since = now
