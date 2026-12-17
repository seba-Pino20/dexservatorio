import logging
import threading
import time
from collections import deque

from backend.api.imagen import draw_detections, encode_jpeg, make_thumbnail
from backend.arranque import validate_classes
from backend.captura.fuente_video import VideoSource
from backend.captura.lector import FrameGrabber
from backend.db.avistamientos import TIME_FORMAT, SightingRecorder, utc_now
from backend.db.connection import connect
from backend.db.especies import species_names
from backend.inferencia.detector import Detector
from backend.inferencia.seguimiento import Tracker, one_per_species
from config import settings

log = logging.getLogger(__name__)

IDLE_WAIT_SECONDS = 0.005
ERROR_WAIT_SECONDS = 1.0
ERROR_LOG_INTERVAL_SECONDS = 10.0


class Pipeline:
    # toma el ultimo cuadro, detecta, sigue a las aves, registra solo las confirmadas y deja listo el JPEG
    # con recuadros, todo queda en memoria
    def __init__(self, grabber, detector, tracker, recorder_factory, display_names, stop_event,
                 clock=time.monotonic, wall_clock=utc_now, draw_boxes=settings.DEBUG_BOXES):
        self._grabber = grabber
        self._detector = detector
        self._tracker = tracker
        self._recorder_factory = recorder_factory
        self._recorder = None
        self._names = display_names
        self._stop = stop_event
        self._clock = clock
        self._wall_clock = wall_clock
        self._draw_boxes = draw_boxes
        self._lock = threading.Lock()
        self._tracking = {"secuencia": 0, "ancho": None, "alto": None, "pistas": []}
        self._subscribers = []
        self._last_inference_time = None
        self._jpeg = None
        self._jpeg_id = 0
        self._birds = []
        self._fps = 0.0
        self._times = deque()
        self._last_frame_id = 0
        self._last_frame_at = clock()
        self._last_error_log = None
        self._thread = None

    # --- lo que lee la API ---

    def snapshot(self):
        with self._lock:
            return {"video_status": self._grabber.status, "fps": self._fps, "birds": list(self._birds)}

    def latest_jpeg(self):
        with self._lock:
            return self._jpeg_id, self._jpeg

    def subscribe(self, callback):
        # quien transmite el video o el seguimiento pide que le avisen en cada cuadro nuevo, en vez de preguntar
        # cada pocos milisegundos, con dos transmisiones preguntando a 100 veces por segundo, la inferencia
        # bajaba de 30 a 4 cuadros por segundo, devuelve la funcion para dejar de recibir avisos
        with self._lock:
            self._subscribers.append(callback)

        def unsubscribe():
            with self._lock:
                if callback in self._subscribers:
                    self._subscribers.remove(callback)

        return unsubscribe

    def tracking(self):
        # las pistas activas con su posicion y su edad, para dibujar los anillos en el navegador
        with self._lock:
            return {**self._tracking, "pistas": list(self._tracking["pistas"])}

    def health(self):
        # solo lectura, cuando se leyo el ultimo cuadro y cuando termino la ultima inferencia
        now = self._wall_clock()
        frame_time = self._grabber.last_frame_time()
        with self._lock:
            inference_time = self._last_inference_time

        def text(moment):
            return moment.strftime(TIME_FORMAT) if moment else None

        def age(moment):
            return round((now - moment).total_seconds(), 1) if moment else None

        return {
            "ultimo_cuadro_utc": text(frame_time),
            "ultima_inferencia_utc": text(inference_time),
            "segundos_desde_ultimo_cuadro": age(frame_time),
            "segundos_desde_ultima_inferencia": age(inference_time),
        }

    # --- ciclo de vida ---

    def start(self):
        self._grabber.start()
        self._thread = threading.Thread(target=self._run, name="inferencia", daemon=True)
        self._thread.start()

    def stop(self):
        self._stop.set()
        if self._thread is not None:
            self._thread.join(timeout=settings.CAMERA_READ_TIMEOUT_SECONDS + 1)
        self._grabber.stop()

    def _run(self):
        try:
            while not self._stop.is_set():
                try:
                    processed = self.process_once()
                except Exception:
                    self._log_error("Error al procesar un cuadro")
                    self._stop.wait(ERROR_WAIT_SECONDS)
                    continue
                if not processed:
                    self._stop.wait(IDLE_WAIT_SECONDS)
        finally:
            if self._recorder is not None:
                self._recorder.close()

    # --- un paso del ciclo ---

    def process_once(self):
        frame_id, frame = self._grabber.latest()
        if frame is None or frame_id == self._last_frame_id:
            return self._idle_tick()
        self._last_frame_id = frame_id
        now = self._clock()
        self._last_frame_at = now

        detections = self._detector.detect(frame)
        with self._lock:
            self._last_inference_time = self._wall_clock()
        tracks = self._tracker.update(detections, now)
        birds = one_per_species(self._tracker.confirmed())
        self._update_thumbnails(frame, birds)
        self._record(birds)
        shown = draw_detections(frame, detections, self._names) if self._draw_boxes else frame
        jpeg = encode_jpeg(shown)

        fps = self._frame_rate(now)
        height, width = frame.shape[:2]
        self._publish(jpeg, birds, fps, self._tracking_data(tracks, now, width, height))
        return True

    def _frame_rate(self, now):
        # promedio movil del ultimo segundo, cuadros que termino el detector, no los que dibuja el navegador
        self._times.append(now)
        while now - self._times[0] > settings.FPS_WINDOW_SECONDS:
            self._times.popleft()
        elapsed = self._times[-1] - self._times[0]
        return (len(self._times) - 1) / elapsed if elapsed > 0 else 0.0

    def _idle_tick(self):
        # sin cuadros nuevos, camara caida, la lista se vacia como si no se viera ningun ave
        now = self._clock()
        if (self._birds or self._tracking["pistas"]) and now - self._last_frame_at > settings.DETECTION_HOLD_SECONDS:
            tracks = self._tracker.update([], now)
            self._publish(None, one_per_species(self._tracker.confirmed()), 0.0,
                          self._tracking_data(tracks, now, self._tracking["ancho"], self._tracking["alto"]))
        return False

    def _tracking_data(self, tracks, now, width, height):
        return {
            "secuencia": self._tracking["secuencia"] + 1,
            "ancho": width,
            "alto": height,
            "pistas": [
                {"id": track.id, "estado": track.state, "edad": round(now - track.first_seen, 3),
                 "visible": track.visible, "bbox": list(track.bbox),
                 # la especie solo existe cuando la pista se confirma, la interfaz la usa para ubicar la ficha
                 "clase": track.codigo_clase}
                for track in tracks
            ],
        }

    def _update_thumbnails(self, frame, birds):
        # la miniatura se cambia solo cuando llega una mejor, por la confianza de ese cuadro, asi no parpadea
        for bird in birds:
            if bird.visible and (bird.thumbnail is None or bird.frame_confidence > bird.thumbnail_confidence):
                jpeg = make_thumbnail(frame, bird.bbox)
                if jpeg is not None:
                    bird.thumbnail = jpeg
                    bird.thumbnail_confidence = bird.frame_confidence

    def _record(self, birds):
        # un fallo de la base no debe cortar el video
        try:
            if self._recorder is None:
                self._recorder = self._recorder_factory()
            self._recorder.record(birds)
        except Exception:
            self._log_error("No se pudo registrar el avistamiento")
            # se cierra y el siguiente cuadro abre uno nuevo, una conexion rota no se arregla sola
            self._drop_recorder()

    def _drop_recorder(self):
        recorder, self._recorder = self._recorder, None
        if recorder is not None:
            try:
                recorder.close()
            except Exception:
                pass

    def _publish(self, jpeg, birds, fps, tracking):
        snapshot = [
            {"codigo_clase": bird.codigo_clase, "confidence": bird.confidence, "thumbnail": bird.thumbnail}
            for bird in birds
        ]
        with self._lock:
            if jpeg is not None:
                self._jpeg = jpeg
                self._jpeg_id += 1
            self._birds = snapshot
            self._fps = fps
            self._tracking = tracking
            subscribers = list(self._subscribers)
        for callback in subscribers:
            try:
                callback()
            except Exception:
                # un aviso que falla, por ejemplo, un cliente que ya se fue, no debe frenar el video
                log.debug("Falló un aviso de cuadro nuevo", exc_info=True)

    def _log_error(self, message):
        # se llama dentro de un except, se limita el ritmo para no llenar el log
        now = self._clock()
        if self._last_error_log is None or now - self._last_error_log >= ERROR_LOG_INTERVAL_SECONDS:
            self._last_error_log = now
            log.exception(message)


def build_pipeline(source, db_path=settings.DB_PATH):
    conn = connect(db_path)
    try:
        names = species_names(conn)
    finally:
        conn.close()
    detector = Detector.load()
    validate_classes(detector.class_names, list(names))

    stop = threading.Event()
    grabber = FrameGrabber(VideoSource(source, sleep=stop.wait), stop)
    # la conexion de la base se abre dentro del hilo que la usa
    return Pipeline(grabber, detector, Tracker(), lambda: SightingRecorder(connect(db_path)), names, stop)
