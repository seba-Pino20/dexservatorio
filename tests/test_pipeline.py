import logging
import sqlite3
import threading
import time
from datetime import datetime, timedelta, timezone

import cv2
import numpy as np
import pytest

from backend.arranque import StartupError
from backend.db.avistamientos import SightingRecorder
from backend.db.connection import connect, create_tables
from backend.db.semilla import load_species
from backend.inferencia import pipeline as pipeline_module
from backend.inferencia.detector import Detection
from backend.inferencia.pipeline import Pipeline, build_pipeline
from backend.inferencia.seguimiento import Tracker
from config import settings

pytestmark = pytest.mark.usefixtures("block_disk_writes")

SWAN = "cisne_de_cuello_negro"
START = datetime(2026, 11, 6, 15, 0, 0, tzinfo=timezone.utc)
NAMES = {SWAN: "Cisne de Cuello Negro"}


class FakeClock:
    def __init__(self):
        self.now = 100.0

    def __call__(self):
        return self.now


class FakeGrabber:
    def __init__(self):
        self.frame_id = 0
        self.frame = None
        self.status = "ok"
        self.started = False
        self.stopped = False
        self.frame_time = None

    def last_frame_time(self):
        return self.frame_time

    def push(self, frame=None):
        self.frame_id += 1
        self.frame = frame if frame is not None else np.zeros((240, 320, 3), dtype=np.uint8)

    def latest(self):
        return self.frame_id, self.frame

    def start(self):
        self.started = True

    def stop(self):
        self.stopped = True


class FakeDetector:
    # Entrega los resultados en orden y repite el último
    def __init__(self, *results):
        self.results = list(results)
        self.calls = 0

    def detect(self, frame):
        self.calls += 1
        return self.results.pop(0) if len(self.results) > 1 else self.results[0]


def swan(confidence=0.9, bbox=(50, 60, 150, 160)):
    return [Detection(SWAN, confidence, bbox)]


@pytest.fixture
def db(conn):
    load_species(conn, settings.SEED_PATH)
    return conn


def make(db, *results, recorder_factory=None, wall_clock=None, draw_boxes=False):
    clock = FakeClock()
    grabber = FakeGrabber()
    detector = FakeDetector(*results)
    stop = threading.Event()
    if recorder_factory is None:
        recorder = SightingRecorder(db, clock=lambda: START + timedelta(seconds=clock.now - 100))
        recorder_factory = lambda: recorder
    extra = {"wall_clock": wall_clock} if wall_clock else {}
    pipe = Pipeline(grabber, detector, Tracker(), recorder_factory, NAMES, stop, clock=clock, draw_boxes=draw_boxes,
                    **extra)
    return pipe, grabber, detector, clock


def sightings(db):
    return db.execute("SELECT COUNT(*) FROM avistamiento_log").fetchone()[0]


def feed(pipe, grabber, clock, seconds, step=0.1):
    # Pasa cuadros a 10 por segundo durante el tiempo indicado. El reloj avanza después de cada cuadro
    for _ in range(round(seconds / step)):
        grabber.push()
        pipe.process_once()
        clock.now += step


def codes(pipe):
    return [bird["codigo_clase"] for bird in pipe.snapshot()["birds"]]


def wait_until(condition, seconds=3.0):
    end = time.monotonic() + seconds
    while time.monotonic() < end:
        if condition():
            return True
        time.sleep(0.005)
    return False


def test_nothing_happens_before_the_first_frame(db):
    pipe, _, detector, _ = make(db, [])
    assert pipe.process_once() is False
    assert detector.calls == 0
    assert pipe.latest_jpeg() == (0, None)
    assert pipe.snapshot()["birds"] == []


def test_each_new_frame_is_processed_once(db):
    pipe, grabber, detector, _ = make(db, [])
    grabber.push()
    assert pipe.process_once() is True
    assert pipe.process_once() is False
    assert detector.calls == 1
    grabber.push()
    assert pipe.process_once() is True
    assert detector.calls == 2


def test_species_appears_after_two_seconds_with_thumbnail_and_is_registered(db):
    pipe, grabber, _, clock = make(db, swan(0.9))
    feed(pipe, grabber, clock, 1.9)
    assert codes(pipe) == [] and sightings(db) == 0
    feed(pipe, grabber, clock, 0.3)
    assert codes(pipe) == [SWAN]
    bird = pipe.snapshot()["birds"][0]
    assert bird["confidence"] == pytest.approx(0.9)
    thumbnail = cv2.imdecode(np.frombuffer(bird["thumbnail"], dtype=np.uint8), cv2.IMREAD_COLOR)
    assert thumbnail.shape == (settings.THUMBNAIL_HEIGHT, settings.THUMBNAIL_WIDTH, 3)
    assert sightings(db) == 1


def test_a_bird_that_leaves_before_two_seconds_is_neither_shown_nor_registered(db):
    pipe, grabber, _, clock = make(db, *([swan(0.9)] * 15), [])
    feed(pipe, grabber, clock, 1.5)
    assert codes(pipe) == []
    feed(pipe, grabber, clock, 3.0)
    assert codes(pipe) == [] and sightings(db) == 0


def test_the_registered_confidence_is_the_average_of_the_track(db):
    pipe, grabber, _, clock = make(db, *([swan(0.8), swan(0.9)] * 15))
    feed(pipe, grabber, clock, 2.5)
    saved = db.execute("SELECT porcentaje_conf FROM avistamiento_log").fetchone()[0]
    assert saved == pytest.approx(0.85, abs=0.01)
    assert pipe.snapshot()["birds"][0]["confidence"] == pytest.approx(0.85, abs=0.02)


def test_two_birds_of_the_same_species_are_one_entry_and_one_sighting(db):
    both = [Detection(SWAN, 0.9, (50, 60, 150, 160)), Detection(SWAN, 0.8, (170, 60, 270, 160))]
    pipe, grabber, _, clock = make(db, both)
    feed(pipe, grabber, clock, 2.5)
    assert codes(pipe) == [SWAN]
    assert sightings(db) == 1


def test_the_same_bird_that_alternates_names_is_registered_with_the_dominant_one(db):
    other = "tagua_comun"
    results = [[Detection(other if n % 5 == 0 else SWAN, 0.9, (50, 60, 150, 160))] for n in range(30)]
    pipe, grabber, _, clock = make(db, *results)
    feed(pipe, grabber, clock, 2.5)
    assert codes(pipe) == [SWAN]
    assert db.execute("SELECT COUNT(*) FROM avistamiento_log").fetchone()[0] == 1


def test_names_without_a_dominant_species_are_not_registered(db):
    other = "tagua_comun"
    results = [[Detection(other if n % 2 else SWAN, 0.9, (50, 60, 150, 160))] for n in range(60)]
    pipe, grabber, _, clock = make(db, *results)
    feed(pipe, grabber, clock, 5.0)
    assert codes(pipe) == [] and sightings(db) == 0


def test_the_five_minute_window_still_applies_to_confirmed_birds(db):
    pipe, grabber, _, clock = make(db, swan())
    feed(pipe, grabber, clock, 2.5)
    assert sightings(db) == 1
    feed(pipe, grabber, clock, 5.0)
    assert sightings(db) == 1
    clock.now += settings.SIGHTING_WINDOW_SECONDS
    feed(pipe, grabber, clock, 1.0)
    assert sightings(db) == 1  # la ave nueva todavía se está analizando
    feed(pipe, grabber, clock, 2.0)
    assert sightings(db) == 2


def box_pixels(jpeg):
    image = cv2.imdecode(np.frombuffer(jpeg, dtype=np.uint8), cv2.IMREAD_COLOR)
    assert image.shape == (240, 320, 3)
    window = image[100:140, 48:53].astype(int)
    return np.abs(window - np.array([0, 235, 255])).sum(axis=2).min()


def test_with_the_debug_flag_the_jpeg_has_the_box_and_the_id_grows(db):
    pipe, grabber, _, _ = make(db, swan(0.9, (50, 60, 150, 160)), draw_boxes=True)
    grabber.push()
    pipe.process_once()
    first_id, jpeg = pipe.latest_jpeg()
    assert box_pixels(jpeg) < 90
    grabber.push()
    pipe.process_once()
    assert pipe.latest_jpeg()[0] == first_id + 1


def test_without_the_debug_flag_the_video_has_no_box(db):
    pipe, grabber, _, _ = make(db, swan(0.9, (50, 60, 150, 160)))
    grabber.push()
    pipe.process_once()
    assert box_pixels(pipe.latest_jpeg()[1]) > 300


def test_the_box_is_off_by_default():
    assert settings.resolve_debug_boxes({}) is False
    assert Pipeline.__init__.__defaults__[-1] == settings.DEBUG_BOXES


# --- datos de seguimiento para los anillos ---

def test_tracking_is_empty_before_the_first_frame(db):
    pipe, _, _, _ = make(db, [])
    assert pipe.tracking() == {"secuencia": 0, "ancho": None, "alto": None, "pistas": []}


def test_an_analyzing_track_is_published_with_its_age_and_box(db):
    pipe, grabber, _, clock = make(db, swan(0.9, (50, 60, 150, 160)))
    feed(pipe, grabber, clock, 1.0)
    data = pipe.tracking()
    assert (data["ancho"], data["alto"]) == (320, 240)
    [track] = data["pistas"]
    assert track["estado"] == "analizando" and track["visible"] is True
    assert track["bbox"] == [50, 60, 150, 160]
    assert track["edad"] == pytest.approx(0.9, abs=0.01)
    assert "codigo_clase" not in track
    assert track["clase"] is None


def test_the_track_becomes_confirmed_at_two_seconds_and_keeps_its_id(db):
    pipe, grabber, _, clock = make(db, swan())
    feed(pipe, grabber, clock, 1.0)
    first_id = pipe.tracking()["pistas"][0]["id"]
    feed(pipe, grabber, clock, 1.5)
    [track] = pipe.tracking()["pistas"]
    assert track["id"] == first_id and track["estado"] == "confirmada" and track["edad"] >= 2.0
    assert track["clase"] == "cisne_de_cuello_negro"


def test_tracking_sequence_grows_with_every_processed_frame(db):
    pipe, grabber, _, clock = make(db, swan())
    feed(pipe, grabber, clock, 0.5)
    assert pipe.tracking()["secuencia"] == 5


def test_a_track_that_leaves_disappears_from_the_tracking_data(db):
    pipe, grabber, _, clock = make(db, *([swan()] * 10), [])
    feed(pipe, grabber, clock, 1.0)
    assert len(pipe.tracking()["pistas"]) == 1
    feed(pipe, grabber, clock, 0.2)
    [track] = pipe.tracking()["pistas"]
    assert track["visible"] is False
    feed(pipe, grabber, clock, 0.5)
    assert pipe.tracking()["pistas"] == []


def test_a_lost_confirmed_track_is_published_as_losing(db):
    pipe, grabber, _, clock = make(db, *([swan()] * 25), [])
    feed(pipe, grabber, clock, 2.5)
    feed(pipe, grabber, clock, 0.5)
    [track] = pipe.tracking()["pistas"]
    assert track["estado"] == "perdiendo" and track["visible"] is False


def test_tracking_empties_when_the_camera_stops_sending_frames(db):
    pipe, grabber, _, clock = make(db, swan())
    feed(pipe, grabber, clock, 1.0)
    assert pipe.tracking()["pistas"] != []
    sequence = pipe.tracking()["secuencia"]
    clock.now += settings.DETECTION_HOLD_SECONDS + 0.5
    pipe.process_once()
    data = pipe.tracking()
    assert data["pistas"] == [] and data["secuencia"] == sequence + 1
    assert (data["ancho"], data["alto"]) == (320, 240)


def test_subscribers_are_notified_on_every_published_frame_and_can_leave(db):
    pipe, grabber, _, clock = make(db, swan())
    calls = []
    unsubscribe = pipe.subscribe(lambda: calls.append(1))
    feed(pipe, grabber, clock, 0.3)
    assert len(calls) == 3
    unsubscribe()
    feed(pipe, grabber, clock, 0.3)
    assert len(calls) == 3
    unsubscribe()  # salir dos veces no falla


def test_a_failing_subscriber_does_not_stop_the_pipeline_or_the_others(db):
    pipe, grabber, _, clock = make(db, swan())
    calls = []

    def broken():
        raise RuntimeError("cliente caído")

    pipe.subscribe(broken)
    pipe.subscribe(lambda: calls.append(1))
    feed(pipe, grabber, clock, 0.3)
    assert len(calls) == 3 and pipe.tracking()["secuencia"] == 3


def test_subscribers_are_also_notified_when_the_camera_goes_silent(db):
    pipe, grabber, _, clock = make(db, swan())
    feed(pipe, grabber, clock, 1.0)
    calls = []
    pipe.subscribe(lambda: calls.append(1))
    clock.now += settings.DETECTION_HOLD_SECONDS + 0.5
    pipe.process_once()
    assert calls == [1]


def test_tracking_returns_a_copy(db):
    pipe, grabber, _, clock = make(db, swan())
    feed(pipe, grabber, clock, 0.5)
    pipe.tracking()["pistas"].clear()
    assert len(pipe.tracking()["pistas"]) == 1


def test_thumbnail_changes_only_when_a_better_one_arrives(db):
    pipe, grabber, _, clock = make(db, *([swan(0.8)] * 23), swan(0.75), swan(0.95))
    feed(pipe, grabber, clock, 2.3)
    first = pipe.snapshot()["birds"][0]["thumbnail"]
    grabber.push()
    pipe.process_once()
    assert pipe.snapshot()["birds"][0]["thumbnail"] is first
    grabber.push()
    pipe.process_once()
    assert pipe.snapshot()["birds"][0]["thumbnail"] is not first


def test_list_empties_when_the_camera_stops_sending_frames(db):
    pipe, grabber, _, clock = make(db, swan())
    feed(pipe, grabber, clock, 2.5)
    assert codes(pipe) == [SWAN]
    jpeg_id = pipe.latest_jpeg()[0]
    clock.now += settings.DETECTION_HOLD_SECONDS - 0.5
    pipe.process_once()
    assert pipe.snapshot()["birds"] != []
    clock.now += 1.0
    pipe.process_once()
    assert pipe.snapshot()["birds"] == []
    assert pipe.latest_jpeg()[0] == jpeg_id


def test_video_status_comes_from_the_grabber(db):
    pipe, grabber, _, _ = make(db, [])
    grabber.status = "reconectando"
    assert pipe.snapshot()["video_status"] == "reconectando"


def test_health_is_empty_before_the_first_frame(db):
    now = datetime(2026, 11, 17, 12, 0, 0, tzinfo=timezone.utc)
    pipe, _, _, _ = make(db, [], wall_clock=lambda: now)
    assert pipe.health() == {
        "ultimo_cuadro_utc": None,
        "ultima_inferencia_utc": None,
        "segundos_desde_ultimo_cuadro": None,
        "segundos_desde_ultima_inferencia": None,
    }


def test_health_reports_last_frame_and_last_inference_in_utc(db):
    wall = {"now": datetime(2026, 11, 17, 12, 0, 0, tzinfo=timezone.utc)}
    pipe, grabber, _, _ = make(db, [], wall_clock=lambda: wall["now"])
    grabber.push()
    grabber.frame_time = wall["now"]
    wall["now"] += timedelta(seconds=1)
    pipe.process_once()
    wall["now"] += timedelta(seconds=2.5)
    health = pipe.health()
    assert health["ultimo_cuadro_utc"] == "2026-11-17 12:00:00"
    assert health["ultima_inferencia_utc"] == "2026-11-17 12:00:01"
    assert health["segundos_desde_ultimo_cuadro"] == 3.5
    assert health["segundos_desde_ultima_inferencia"] == 2.5


def test_health_is_read_only_and_does_not_run_detection(db):
    pipe, grabber, detector, _ = make(db, swan())
    grabber.push()
    pipe.process_once()
    calls = detector.calls
    for _ in range(3):
        pipe.health()
    assert detector.calls == calls
    assert pipe.latest_jpeg()[0] == 1
    assert sightings(db) == 0


def test_fps_is_computed_from_frame_times(db):
    pipe, grabber, _, clock = make(db, [])
    for _ in range(11):
        grabber.push()
        pipe.process_once()
        clock.now += 0.1
    assert pipe.snapshot()["fps"] == pytest.approx(10.0)


def test_a_database_error_does_not_stop_the_video_and_is_logged_slowly(db, caplog):
    class BrokenRecorder:
        def record(self, birds):
            raise sqlite3.OperationalError("base bloqueada")

    pipe, grabber, _, clock = make(db, swan(), recorder_factory=BrokenRecorder)
    with caplog.at_level(logging.ERROR):
        for _ in range(6):
            grabber.push()
            clock.now += 0.1
            pipe.process_once()
    assert pipe.latest_jpeg()[0] == 6
    assert caplog.text.count("No se pudo registrar el avistamiento") == 1


def test_thread_runs_and_stops_and_closes_the_recorder(db):
    closed = []

    class Recorder:
        def record(self, birds):
            pass

        def close(self):
            closed.append(True)

    grabber = FakeGrabber()
    stop = threading.Event()
    pipe = Pipeline(grabber, FakeDetector(swan()), Tracker(), Recorder, NAMES, stop)
    pipe.start()
    assert grabber.started
    grabber.push()
    assert wait_until(lambda: pipe.latest_jpeg()[0] >= 1)
    started = time.monotonic()
    pipe.stop()
    assert time.monotonic() - started < 2.0
    assert grabber.stopped and closed == [True]
    assert not pipe._thread.is_alive()


def test_thread_survives_a_detector_error(monkeypatch, caplog):
    monkeypatch.setattr(pipeline_module, "ERROR_WAIT_SECONDS", 0.01)

    class FlakyDetector:
        def __init__(self):
            self.calls = 0

        def detect(self, frame):
            self.calls += 1
            if self.calls == 1:
                raise RuntimeError("fallo de prueba")
            return []

    grabber = FakeGrabber()
    stop = threading.Event()
    recorder = type("R", (), {"record": lambda self, birds: None, "close": lambda self: None})
    pipe = Pipeline(grabber, FlakyDetector(), Tracker(), recorder, NAMES, stop)
    with caplog.at_level(logging.ERROR):
        pipe.start()
        grabber.push()
        assert wait_until(lambda: "Error al procesar un cuadro" in caplog.text)
        grabber.push()
        assert wait_until(lambda: pipe.latest_jpeg()[0] >= 1)
        pipe.stop()


# --- armado real, con modelo simulado ---

class FakeLoadedDetector:
    def __init__(self, names):
        self.class_names = names


@pytest.fixture
def seeded_db_path(tmp_path):
    path = tmp_path / "armado.db"
    conn = connect(path)
    create_tables(conn)
    load_species(conn, settings.SEED_PATH)
    conn.close()
    return path


def test_build_pipeline_with_matching_classes(monkeypatch, seeded_db_path):
    names = ["cisne_de_cuello_negro", "tagua_comun", "queltehue", "loica", "martin_pescador", "chucao"]
    monkeypatch.setattr(pipeline_module.Detector, "load", classmethod(lambda cls: FakeLoadedDetector(names)))
    pipe = build_pipeline("videos/demo.mp4", db_path=seeded_db_path)
    assert isinstance(pipe, Pipeline)
    assert pipe._names["martin_pescador"] == "Martín Pescador Grande"


def test_build_pipeline_refuses_to_start_when_classes_do_not_match(monkeypatch, seeded_db_path):
    names = ["cisne_de_cuello_negro", "tagua_comun", "queltehue", "loica", "martin_pescador", "ave_nueva"]
    monkeypatch.setattr(pipeline_module.Detector, "load", classmethod(lambda cls: FakeLoadedDetector(names)))
    with pytest.raises(StartupError, match="ave_nueva") as error:
        build_pipeline("videos/demo.mp4", db_path=seeded_db_path)
    assert "chucao" in str(error.value)


def test_fps_is_the_moving_average_of_the_last_second(db):
    # 30 cuadros por segundo durante 2 s y despues 10 por segundo, la ventana de 1 s ya no ve los 30
    pipe, grabber, _, clock = make(db, [])
    for _ in range(60):
        grabber.push()
        pipe.process_once()
        clock.now += 1 / 30
    for _ in range(12):
        grabber.push()
        pipe.process_once()
        clock.now += 0.1
    assert settings.FPS_WINDOW_SECONDS == 1.0
    assert pipe.snapshot()["fps"] == pytest.approx(10.0)
