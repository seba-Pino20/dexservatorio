import logging
from datetime import datetime, timedelta, timezone

from config import settings

TIME_FORMAT = "%Y-%m-%d %H:%M:%S"

log = logging.getLogger(__name__)


def utc_now():
    return datetime.now(timezone.utc)


class SightingRecorder:
    # registra cada especie como maximo una vez por ventana, contada desde su ultimo registro
    # el ultimo registro se lee de la base, asi la ventana sigue valiendo si se reinicia el sistema
    def __init__(self, conn, clock=utc_now):
        self._conn = conn
        self._clock = clock
        self._species_ids = {}
        self._last = {}

    def close(self):
        self._conn.close()

    def record(self, birds):
        now = self._clock()
        if now.tzinfo is None:
            raise ValueError("La hora del avistamiento debe tener zona horaria")
        # se trabaja en segundos enteros, igual que lo que se guarda
        now = now.astimezone(timezone.utc).replace(microsecond=0)
        window = timedelta(seconds=settings.SIGHTING_WINDOW_SECONDS)

        registered = []
        for bird in birds:
            if not bird.visible or bird.confidence < settings.CONFIDENCE_THRESHOLD:
                continue
            id_especie = self._species_id(bird.codigo_clase)
            if id_especie is None:
                continue
            last = self._last_time(bird.codigo_clase, id_especie)
            if last is not None and now - last < window:
                continue
            try:
                self._conn.execute(
                    "INSERT INTO avistamiento_log (id_especie, porcentaje_conf, fecha_hora) VALUES (?, ?, ?)",
                    (id_especie, bird.confidence, now.strftime(TIME_FORMAT)),
                )
                self._conn.commit()
            except Exception:
                # sin rollback la insercion quedaba pendiente y el siguiente intento guardaba dos filas
                self._conn.rollback()
                raise
            # solo despues de confirmar, si fallo el proximo cuadro lo intenta de nuevo
            self._last[bird.codigo_clase] = now
            registered.append(bird.codigo_clase)
        return registered

    def _species_id(self, codigo_clase):
        if codigo_clase not in self._species_ids:
            row = self._conn.execute(
                "SELECT id_especie FROM especie WHERE codigo_clase = ?", (codigo_clase,)
            ).fetchone()
            self._species_ids[codigo_clase] = row["id_especie"] if row else None
            if row is None:
                log.warning("La clase %s del modelo no está en la tabla especie, no se registra", codigo_clase)
        return self._species_ids[codigo_clase]

    def _last_time(self, codigo_clase, id_especie):
        if codigo_clase not in self._last:
            last = self._conn.execute(
                "SELECT MAX(fecha_hora) FROM avistamiento_log WHERE id_especie = ?", (id_especie,)
            ).fetchone()[0]
            moment = datetime.strptime(last, TIME_FORMAT).replace(tzinfo=timezone.utc) if last else None
            self._last[codigo_clase] = moment
        return self._last[codigo_clase]
