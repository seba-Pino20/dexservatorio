import logging
import threading
from datetime import datetime, timezone

from config import settings

log = logging.getLogger(__name__)


def utc_now():
    return datetime.now(timezone.utc)


class FrameGrabber:
    # lee el video sin parar y guarda solo el ultimo cuadro, asi nunca se acumulan cuadros viejos
    def __init__(self, source, stop_event, wall_clock=utc_now):
        self._source = source
        self._stop = stop_event
        self._wall_clock = wall_clock
        self._lock = threading.Lock()
        self._frame = None
        self._frame_id = 0
        self._frame_time = None
        self._thread = None

    @property
    def status(self):
        return self._source.status

    def latest(self):
        with self._lock:
            return self._frame_id, self._frame

    def last_frame_time(self):
        # hora UTC del ultimo cuadro leido, o none si todavia no llego ninguno
        with self._lock:
            return self._frame_time

    def start(self):
        self._thread = threading.Thread(target=self._run, name="captura", daemon=True)
        self._thread.start()

    def stop(self):
        self._stop.set()
        if self._thread is not None:
            self._thread.join(timeout=settings.CAMERA_READ_TIMEOUT_SECONDS + 1)
        self._source.close()

    def _run(self):
        while not self._stop.is_set():
            try:
                frame = self._source.read()
            except Exception as exc:
                # solo el tipo del error, porque el texto puede traer la URL con la clave
                log.warning("Error al leer el video: %s", type(exc).__name__)
                self._stop.wait(settings.CAMERA_RETRY_SECONDS)
                continue
            if frame is not None:
                with self._lock:
                    self._frame = frame
                    self._frame_id += 1
                    self._frame_time = self._wall_clock()
