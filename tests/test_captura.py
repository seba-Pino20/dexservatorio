import logging
import threading
import time

import cv2
import numpy as np
import pytest

from backend.captura.fuente_video import VideoSource
from backend.captura.lector import FrameGrabber
from backend.captura.origen import VideoSourceNotConfigured, get_video_source, mask_source, source_type
from config import settings

RTSP_URL = "rtsp://camara.test/stream"
HTTP_URL = "http://camara.test:8080/video"


def frame(value):
    return np.full((2, 2, 3), value, dtype=np.uint8)


class FakeCapture:
    def __init__(self, frames, opened=True, fps=30.0):
        self.frames = list(frames)
        self.opened = opened
        self.fps = fps
        self.released = False

    def isOpened(self):
        return self.opened

    def read(self):
        if self.frames:
            return True, self.frames.pop(0)
        return False, None

    def get(self, prop):
        return self.fps

    def release(self):
        self.released = True


class FakeFactory:
    # Entrega las capturas en orden. Cuando se acaban, simula que no se puede abrir
    def __init__(self, *captures):
        self.captures = list(captures)
        self.calls = []

    def __call__(self, source, kind):
        self.calls.append((source, kind))
        return self.captures.pop(0) if self.captures else None


class FakeClock:
    def __init__(self):
        self.now = 0.0
        self.sleeps = []

    def __call__(self):
        return self.now

    def sleep(self, seconds):
        self.sleeps.append(seconds)
        self.now += seconds


def make_source(source, *captures):
    clock = FakeClock()
    factory = FakeFactory(*captures)
    return VideoSource(source, capture_factory=factory, sleep=clock.sleep, clock=clock), factory, clock


# --- tipo de origen y enmascarado ---

@pytest.mark.parametrize("source, expected", [
    ("rtsp://camara.test/stream", "rtsp"),
    ("RTSP://camara.test/stream", "rtsp"),
    ("http://camara.test:8080/video", "http"),
    ("HTTPS://camara.test/video", "http"),
    ("data/videos/demo.mp4", "file"),
    ("C:\\videos\\demo.mp4", "file"),
    ("http_demo.mp4", "file"),
])
def test_source_type_by_start_of_text(source, expected):
    assert source_type(source) == expected


@pytest.mark.parametrize("url", [
    "http://usuario:clave123@camara.test:8080/video",
    "rtsp://usuario:clave123@camara.test/stream",
    "http://usuario:clave@123@camara.test/video",
    "rtsp://admin:p%40ss%3Aword@camara.test/stream",
])
def test_password_is_masked(url):
    masked = mask_source(url)
    assert "clave123" not in masked and "clave@123" not in masked and "p%40ss" not in masked
    assert "****@camara.test" in masked
    assert ("usuario" in masked) or ("admin" in masked)


def test_query_password_is_masked_and_other_values_stay():
    masked = mask_source("http://camara.test/video?user=ana&password=secreto&fps=10")
    assert "secreto" not in masked
    assert "user=ana" in masked and "fps=10" in masked and "password=****" in masked


def test_url_without_credentials_and_files_are_unchanged():
    assert mask_source(HTTP_URL) == HTTP_URL
    assert mask_source("data/videos/demo.mp4") == "data/videos/demo.mp4"


def test_invalid_url_is_never_echoed():
    assert "clave" not in mask_source("http://usuario:clave@[camara/video")


def test_source_from_environment():
    assert get_video_source({settings.VIDEO_SOURCE_ENV: "  data/videos/demo.mp4 "}) == "data/videos/demo.mp4"


@pytest.mark.parametrize("environ", [{}, {settings.VIDEO_SOURCE_ENV: "   "}])
def test_missing_environment_variable_gives_clear_error(environ):
    with pytest.raises(VideoSourceNotConfigured, match=settings.VIDEO_SOURCE_ENV):
        get_video_source(environ)


# --- lectura de los tres tipos ---

@pytest.mark.parametrize("source, kind", [
    (RTSP_URL, "rtsp"),
    (HTTP_URL, "http"),
    ("https://camara.test/video", "http"),
    ("videos/demo.mp4", "file"),
])
def test_reads_frames_for_each_source_type(source, kind):
    video, factory, _ = make_source(source, FakeCapture([frame(1), frame(2)]))
    assert video.read()[0, 0, 0] == 1
    assert video.read()[0, 0, 0] == 2
    assert factory.calls == [(source, kind)]
    assert video.status == "ok"


# --- reintento cada 3 segundos ---

@pytest.mark.parametrize("source", [RTSP_URL, HTTP_URL, "videos/demo.mp4"])
def test_retries_every_three_seconds_when_it_cannot_open(source):
    good = FakeCapture([frame(7)])
    video, _, clock = make_source(source, None, FakeCapture([], opened=False), good)
    assert video.read() is None
    assert video.status == "reconectando"
    assert video.read() is None
    assert video.read()[0, 0, 0] == 7
    assert video.status == "ok"
    assert clock.sleeps[:2] == [settings.CAMERA_RETRY_SECONDS] * 2
    assert settings.CAMERA_RETRY_SECONDS == 3


@pytest.mark.parametrize("source", [RTSP_URL, HTTP_URL])
def test_network_stream_reconnects_after_signal_cut_and_does_not_loop(source):
    first = FakeCapture([frame(1)])
    second = FakeCapture([frame(2)])
    video, factory, clock = make_source(source, first, second)
    assert video.read()[0, 0, 0] == 1
    assert video.read() is None
    assert first.released
    assert clock.sleeps == [settings.CAMERA_RETRY_SECONDS]
    assert video.status == "reconectando"
    assert video.read()[0, 0, 0] == 2
    assert len(factory.calls) == 2


def test_file_loops_at_the_end_without_waiting():
    first = FakeCapture([frame(1)])
    second = FakeCapture([frame(2)])
    video, factory, clock = make_source("videos/demo.mp4", first, second)
    assert video.read()[0, 0, 0] == 1
    assert video.read()[0, 0, 0] == 2
    assert first.released
    assert settings.CAMERA_RETRY_SECONDS not in clock.sleeps
    assert len(factory.calls) == 2


def test_file_that_gives_no_frames_does_not_loop_forever():
    video, factory, clock = make_source("videos/roto.mp4", FakeCapture([]), FakeCapture([]))
    assert video.read() is None
    assert clock.sleeps == [settings.CAMERA_RETRY_SECONDS]
    assert len(factory.calls) == 1


# --- velocidad original de los archivos ---

def test_file_is_paced_at_its_own_speed():
    video, _, clock = make_source("videos/demo.mp4", FakeCapture([frame(i) for i in range(5)], fps=10.0))
    for _ in range(5):
        assert video.read() is not None
    assert clock.now == pytest.approx(0.4)


def test_file_without_fps_uses_default_speed():
    video, _, clock = make_source("videos/demo.mp4", FakeCapture([frame(i) for i in range(3)], fps=0.0))
    for _ in range(3):
        video.read()
    assert clock.now == pytest.approx(2 / settings.FILE_DEFAULT_FPS)


def test_network_stream_is_not_paced():
    video, _, clock = make_source(HTTP_URL, FakeCapture([frame(i) for i in range(5)], fps=10.0))
    for _ in range(5):
        video.read()
    assert clock.now == 0


# --- la clave no sale en los logs ---

def test_logs_do_not_show_the_password(caplog):
    url = "rtsp://usuario:secreto99@camara.test/stream"
    video, _, _ = make_source(url, FakeCapture([frame(1)]))
    with caplog.at_level(logging.INFO):
        video.read()
        video.read()
    assert "secreto99" not in caplog.text
    assert "****" in caplog.text
    assert "secreto99" not in video.label


# --- lector del último cuadro ---

class FakeSource:
    # Entrega los cuadros y después espera como si la cámara no enviara nada
    def __init__(self, frames, stop):
        self.frames = list(frames)
        self.stop = stop
        self.status = "ok"
        self.closed = False

    def read(self):
        if self.frames:
            return self.frames.pop(0)
        self.stop.wait(0.01)
        return None

    def close(self):
        self.closed = True


def wait_until(condition, seconds=2.0):
    end = time.monotonic() + seconds
    while time.monotonic() < end:
        if condition():
            return True
        time.sleep(0.005)
    return False


def test_grabber_keeps_only_the_latest_frame():
    stop = threading.Event()
    source = FakeSource([frame(i) for i in range(1, 6)], stop)
    grabber = FrameGrabber(source, stop)
    assert grabber.latest() == (0, None)
    grabber.start()
    assert wait_until(lambda: grabber.latest()[0] == 5)
    frame_id, last = grabber.latest()
    assert last[0, 0, 0] == 5
    grabber.stop()
    assert source.closed


def test_grabber_records_the_time_of_the_last_frame():
    stop = threading.Event()
    moments = iter(range(1000, 2000))
    grabber = FrameGrabber(FakeSource([frame(1), frame(2)], stop), stop, wall_clock=lambda: next(moments))
    assert grabber.last_frame_time() is None
    grabber.start()
    assert wait_until(lambda: grabber.latest()[0] == 2)
    assert grabber.last_frame_time() == 1001
    grabber.stop()


def test_grabber_stops_quickly():
    stop = threading.Event()
    grabber = FrameGrabber(FakeSource([], stop), stop)
    grabber.start()
    started = time.monotonic()
    grabber.stop()
    assert time.monotonic() - started < 1.0
    assert not grabber._thread.is_alive()


def test_grabber_survives_a_read_error_and_hides_the_message(caplog):
    stop = threading.Event()

    class Failing(FakeSource):
        def read(self):
            if not getattr(self, "failed", False):
                self.failed = True
                raise RuntimeError("fallo con usuario:secreto99@camara.test")
            return super().read()

    source = Failing([frame(9)], stop)
    grabber = FrameGrabber(source, stop)
    original_wait = stop.wait
    stop.wait = lambda timeout=None: original_wait(0.01)
    with caplog.at_level(logging.WARNING):
        grabber.start()
        assert wait_until(lambda: grabber.latest()[0] == 1)
        grabber.stop()
    assert "RuntimeError" in caplog.text
    assert "secreto99" not in caplog.text


# --- video real, solo si hay uno en data/videos ---

def test_real_video_if_available():
    videos = sorted((settings.BASE_DIR / "data" / "videos").glob("*.mp4"))
    if not videos:
        pytest.skip("No hay archivos .mp4 en data/videos, se necesita un video real para esta prueba")
    video = VideoSource(str(videos[0]))
    try:
        for _ in range(5):
            image = video.read()
            assert image is not None and image.ndim == 3 and image.shape[0] > 0
    finally:
        video.close()


# --- sin limite de velocidad, solo para medir ---

def test_unpaced_flag_is_off_by_default_and_only_turns_on_with_its_variable():
    assert settings.UNPACED_VIDEO_ENV == "DEXSERVATORIO_SIN_LIMITE"
    assert settings.resolve_unpaced_video({}) is False
    assert settings.resolve_unpaced_video({"DEXSERVATORIO_SIN_LIMITE": "0"}) is False
    assert settings.resolve_unpaced_video({"DEXSERVATORIO_SIN_LIMITE": "1"}) is True


def test_unpaced_file_is_read_without_waiting(monkeypatch):
    monkeypatch.setenv("DEXSERVATORIO_SIN_LIMITE", "1")
    video, _, clock = make_source("videos/demo.mp4", FakeCapture([frame(i) for i in range(5)], fps=10.0))
    for _ in range(5):
        assert video.read() is not None
    assert clock.now == 0 and clock.sleeps == []


def test_without_the_variable_the_file_keeps_its_speed(monkeypatch):
    monkeypatch.delenv("DEXSERVATORIO_SIN_LIMITE", raising=False)
    video, _, clock = make_source("videos/demo.mp4", FakeCapture([frame(i) for i in range(5)], fps=10.0))
    for _ in range(5):
        video.read()
    assert clock.now == pytest.approx(0.4)


def test_no_launcher_or_package_file_turns_off_the_limit():
    root = settings.BASE_DIR
    files = [p for pattern in ("*.bat", "*.sh", "*.ps1", "*.service", "*.json", "*.txt", "*.md")
             for p in root.rglob(pattern)
             if not any(part in (".venv", "node_modules", "tests", "docs") for part in p.relative_to(root).parts)]
    assert files
    for path in files:
        assert "DEXSERVATORIO_SIN_LIMITE" not in path.read_text(encoding="utf-8", errors="ignore"), path
