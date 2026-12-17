import subprocess
import sys

import numpy as np
import pytest

from backend.inferencia.detector import Detection, Detector
from backend.inferencia.dispositivo import resolve_device
from config import settings


class FakeBoxes:
    def __init__(self, cls, conf, xyxy):
        self.cls = np.array(cls, dtype=float)
        self.conf = np.array(conf, dtype=float)
        self.xyxy = np.array(xyxy, dtype=float).reshape(-1, 4)


class FakeResult:
    def __init__(self, boxes):
        self.boxes = boxes


class FakeModel:
    names = {0: "cisne_de_cuello_negro", 1: "tagua_comun"}

    def __init__(self, boxes):
        self._boxes = boxes
        self.calls = []

    def predict(self, frame, **kwargs):
        self.calls.append((frame, kwargs))
        return [FakeResult(self._boxes)]


# --- dispositivo ---

def test_auto_uses_gpu_when_cuda_exists():
    assert resolve_device("auto", has_cuda=lambda: True) == 0


def test_auto_uses_cpu_when_there_is_no_cuda():
    assert resolve_device("auto", has_cuda=lambda: False) == "cpu"


@pytest.mark.parametrize("setting", ["cpu", "0"])
def test_explicit_device_is_kept(setting):
    assert resolve_device(setting, has_cuda=lambda: True) == setting


# --- detector con modelo simulado, sin GPU ---

def test_detections_are_converted_with_class_names_and_integer_boxes():
    model = FakeModel(FakeBoxes([1, 0], [0.91, 0.72], [[10.4, 20.6, 100.2, 200.9], [5, 6, 50, 60]]))
    detections = Detector(model, "cpu").detect(np.zeros((8, 8, 3), dtype=np.uint8))
    assert detections == [
        Detection("tagua_comun", 0.91, (10, 21, 100, 201)),
        Detection("cisne_de_cuello_negro", 0.72, (5, 6, 50, 60)),
    ]


def test_no_boxes_gives_empty_list():
    assert Detector(FakeModel(FakeBoxes([], [], [])), "cpu").detect(np.zeros((8, 8, 3), dtype=np.uint8)) == []


def test_predict_uses_threshold_and_never_saves_anything():
    model = FakeModel(FakeBoxes([], [], []))
    frame = np.zeros((8, 8, 3), dtype=np.uint8)
    Detector(model, 0).detect(frame)
    sent_frame, options = model.calls[0]
    assert sent_frame is frame
    assert options["conf"] == settings.CONFIDENCE_THRESHOLD == 0.70
    assert options["imgsz"] == settings.IMAGE_SIZE
    assert options["device"] == 0
    assert options["verbose"] is False
    assert options["save"] is False and options["save_txt"] is False and options["save_crop"] is False


def test_warm_up_runs_on_an_in_memory_frame():
    model = FakeModel(FakeBoxes([], [], []))
    Detector(model, "cpu").warm_up()
    frame, _ = model.calls[0]
    assert frame.shape == (settings.IMAGE_SIZE, settings.IMAGE_SIZE, 3)


def test_class_names_come_from_the_model():
    assert Detector(FakeModel(FakeBoxes([], [], [])), "cpu").class_names == ["cisne_de_cuello_negro", "tagua_comun"]


# --- sin internet y sin escribir archivos, con el modelo real ---

def test_inference_makes_no_network_attempts_and_saves_nothing():
    if not settings.MODEL_PATH.exists():
        pytest.skip("Falta models/modelo_aves_humedal.pt, se necesita el modelo real")
    # Va en un proceso aparte para contar también lo que pasa al importar Ultralytics
    result = subprocess.run(
        [sys.executable, "-m", "scripts.verificar_sin_red"],
        cwd=settings.BASE_DIR, capture_output=True, text=True, timeout=300,
    )
    assert result.returncode == 0, result.stdout + result.stderr
    assert "Total de intentos: 0" in result.stdout
    assert "Resultado: correcto" in result.stdout
