import logging
import math
import os
import time

import cv2

from backend.captura.origen import mask_source, source_type
from config import settings

log = logging.getLogger(__name__)


def open_capture(source, kind):
    if kind == "rtsp":
        # por TCP no se pierden paquetes y no aparecen cuadros rotos
        os.environ.setdefault("OPENCV_FFMPEG_CAPTURE_OPTIONS", "rtsp_transport;tcp")
    if kind == "file":
        return cv2.VideoCapture(source, cv2.CAP_FFMPEG)
    # con tiempo de espera, una senal congelada falla y se reintenta en vez de quedar colgada
    timeout_ms = int(settings.CAMERA_READ_TIMEOUT_SECONDS * 1000)
    params = [cv2.CAP_PROP_OPEN_TIMEOUT_MSEC, timeout_ms, cv2.CAP_PROP_READ_TIMEOUT_MSEC, timeout_ms]
    return cv2.VideoCapture(source, cv2.CAP_FFMPEG, params)


class VideoSource:
    def __init__(self, source, capture_factory=open_capture, sleep=time.sleep, clock=time.monotonic, unpaced=None):
        self.kind = source_type(source)
        self.label = f"{self.kind} {mask_source(source)}"
        self.status = "reconectando"
        self._source = source
        self._factory = capture_factory
        self._sleep = sleep
        self._clock = clock
        self._capture = None
        self._frames = 0
        self._interval = None
        self._next_frame_at = None
        # sin limite solo con la variable de entorno, para medir cuantos cuadros alcanza a procesar el detector
        self._unpaced = settings.resolve_unpaced_video() if unpaced is None else unpaced
        if self._unpaced and self.kind == "file":
            log.warning("Video sin limite de velocidad (%s), solo para medir el rendimiento", settings.UNPACED_VIDEO_ENV)

    def read(self):
        # devuelve un cuadro o none, si falla, espera el reintento antes de volver
        for _ in range(2):
            capture = self._ensure_open()
            if capture is None:
                break
            ok, frame = capture.read()
            if ok and frame is not None:
                self._frames += 1
                self._set_status("ok")
                if self.kind == "file" and not self._unpaced:
                    self._pace()
                return frame
            had_frames = self._frames > 0
            self._close_capture()
            # al terminar un archivo se abre de nuevo para repetirlo, una senal de red cortada no se repite asi
            if not (self.kind == "file" and had_frames):
                break
        self._set_status("reconectando")
        self._sleep(settings.CAMERA_RETRY_SECONDS)
        return None

    def close(self):
        self._close_capture()

    def _ensure_open(self):
        if self._capture is not None:
            return self._capture
        capture = self._factory(self._source, self.kind)
        if capture is None or not capture.isOpened():
            if capture is not None:
                capture.release()
            return None
        self._capture = capture
        self._frames = 0
        self._next_frame_at = None
        if self.kind == "file":
            fps = capture.get(cv2.CAP_PROP_FPS)
            valid = fps is not None and math.isfinite(fps) and fps > 0
            self._interval = 1.0 / (fps if valid else settings.FILE_DEFAULT_FPS)
        return capture

    def _close_capture(self):
        if self._capture is not None:
            self._capture.release()
        self._capture = None

    def _pace(self):
        # los archivos se reproducen a su velocidad original, sin rafagas para recuperar atraso
        now = self._clock()
        if self._next_frame_at is None or self._next_frame_at < now:
            self._next_frame_at = now
        else:
            self._sleep(self._next_frame_at - now)
        self._next_frame_at += self._interval

    def _set_status(self, status):
        if status == self.status:
            return
        if status == "ok":
            log.info("Video disponible: %s", self.label)
        else:
            log.warning("Se perdió la señal de video, se reintenta cada %s s: %s",
                        settings.CAMERA_RETRY_SECONDS, self.label)
        self.status = status
