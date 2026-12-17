from pathlib import Path

import pytest

from backend import arranque
from backend.arranque import StartupError, preflight
from backend.inferencia import detector as detector_module
from backend.inferencia.modelo import ENGINE_IMAGE_SIZE, ModelChoiceError, parse_choice, select_model
from config import settings
from scripts import exportar_tensorrt, medir_fps


@pytest.fixture
def files(tmp_path):
    weights = tmp_path / "modelo.pt"
    weights.write_bytes(b"pt")
    return weights, tmp_path / "modelo.engine"


# --- eleccion del modelo ---

def test_windows_always_uses_the_pt_model(files):
    weights, engine = files
    engine.write_bytes(b"engine")
    assert select_model({}, jetson=lambda: False, engine=engine, weights=weights) == (weights, "pytorch")


def test_jetson_uses_the_engine_only_once_it_exists(files):
    weights, engine = files
    assert select_model({}, jetson=lambda: True, engine=engine, weights=weights) == (weights, "pytorch")
    engine.write_bytes(b"engine")
    assert select_model({}, jetson=lambda: True, engine=engine, weights=weights) == (engine, "tensorrt")


def test_variable_forces_or_disables_tensorrt(files):
    weights, engine = files
    engine.write_bytes(b"engine")
    yes = {settings.TENSORRT_ENV: "si"}
    no = {settings.TENSORRT_ENV: " NO "}
    assert select_model(yes, jetson=lambda: False, engine=engine, weights=weights) == (engine, "tensorrt")
    assert select_model(no, jetson=lambda: True, engine=engine, weights=weights) == (weights, "pytorch")


@pytest.mark.parametrize("value", ["1", "true", "engine", "tensorrt"])
def test_invalid_tensorrt_value_gives_a_clear_error(value):
    with pytest.raises(ModelChoiceError, match=settings.TENSORRT_ENV):
        parse_choice({settings.TENSORRT_ENV: value})


def test_engine_is_next_to_the_model_and_ignored_by_git():
    assert settings.ENGINE_PATH.parent == settings.MODEL_PATH.parent and settings.ENGINE_PATH.suffix == ".engine"
    gitignore = (settings.BASE_DIR / ".gitignore").read_text(encoding="utf-8").splitlines()
    assert "*.engine" in gitignore and "*.onnx" in gitignore


# --- arranque ---

@pytest.fixture
def ready(tmp_path, monkeypatch):
    db = tmp_path / "base.db"
    db.write_bytes(b"")
    weights = tmp_path / "modelo.pt"
    weights.write_bytes(b"pt")
    monkeypatch.setattr(settings, "DB_PATH", db)
    monkeypatch.setattr(settings, "MODEL_PATH", weights)
    monkeypatch.setattr(settings, "ENGINE_PATH", tmp_path / "modelo.engine")
    monkeypatch.setattr(arranque, "check_font", lambda: None)
    return {settings.VIDEO_SOURCE_ENV: "video.mp4"}


def test_forced_tensorrt_without_engine_stops_the_start(ready):
    with pytest.raises(StartupError, match="exportar_tensorrt"):
        preflight({**ready, settings.TENSORRT_ENV: "si"})


def test_engine_with_another_image_size_stops_the_start(ready, monkeypatch):
    settings.ENGINE_PATH.write_bytes(b"engine")
    monkeypatch.setattr(settings, "IMAGE_SIZE", 1280)
    with pytest.raises(StartupError, match=str(ENGINE_IMAGE_SIZE)):
        preflight({**ready, settings.TENSORRT_ENV: "si"})
    monkeypatch.setattr(settings, "IMAGE_SIZE", ENGINE_IMAGE_SIZE)
    assert preflight({**ready, settings.TENSORRT_ENV: "si"}) == "video.mp4"


def test_invalid_tensorrt_value_stops_the_start(ready):
    with pytest.raises(StartupError, match=settings.TENSORRT_ENV):
        preflight({**ready, settings.TENSORRT_ENV: "quizas"})


def test_windows_start_still_uses_the_pt_and_its_message(ready, monkeypatch):
    assert preflight(ready) == "video.mp4"
    monkeypatch.setattr(settings, "MODEL_PATH", Path(settings.MODEL_PATH).with_name("no.pt"))
    with pytest.raises(StartupError, match="copiar_modelo"):
        preflight(ready)


def test_detector_loads_the_selected_model(monkeypatch):
    loaded = []

    class FakeYolo:
        names = {0: "a"}

        def __init__(self, path, task=None):
            loaded.append((path, task))

    monkeypatch.setattr(detector_module, "load_yolo", lambda: FakeYolo)
    monkeypatch.setattr(detector_module, "select_model", lambda: (Path("elegido.engine"), "tensorrt"))
    monkeypatch.setattr(detector_module, "resolve_device", lambda setting: "cpu")
    monkeypatch.setattr(detector_module.Detector, "warm_up", lambda self: None)
    detector_module.Detector.load()
    assert loaded == [("elegido.engine", "detect")]


# --- exportacion ---

class FakeExportYolo:
    def __init__(self, path, task=None):
        self.path = Path(path)
        self.names = {0: "cisne_de_cuello_negro", 1: "chucao"}
        self.exported = None

    def export(self, **kwargs):
        FakeExportYolo.kwargs = kwargs
        self.path.with_suffix(".onnx").write_bytes(b"onnx")
        engine = self.path.with_suffix(".engine")
        engine.write_bytes(b"engine")
        return str(engine)

    def predict(self, *args, **kwargs):
        return []


@pytest.fixture
def export_files(tmp_path, monkeypatch):
    weights = tmp_path / "modelo_aves_humedal.pt"
    weights.write_bytes(b"pt")
    monkeypatch.setattr(settings, "MODEL_PATH", weights)
    monkeypatch.setattr(settings, "ENGINE_PATH", tmp_path / "modelo_aves_humedal.engine")
    return weights


def run_export(argv=(), jetson=True, tools=()):
    return exportar_tensorrt.main(list(argv), jetson=lambda: jetson, tools=lambda: list(tools),
                                  yolo_loader=lambda: FakeExportYolo)


def test_export_refuses_outside_a_jetson(export_files, capsys):
    assert run_export(jetson=False) == 1
    assert "solo sirve para la GPU donde se crea" in capsys.readouterr().err


def test_export_never_replaces_an_engine_without_asking(export_files, capsys):
    settings.ENGINE_PATH.write_bytes(b"viejo")
    assert run_export() == 1 and settings.ENGINE_PATH.read_bytes() == b"viejo"
    assert "--reemplazar" in capsys.readouterr().err


def test_export_lists_what_is_missing(export_files, capsys):
    assert run_export(tools=["Falta tensorrt, viene con JetPack"]) == 1
    assert "Falta tensorrt" in capsys.readouterr().err and not settings.ENGINE_PATH.exists()


def test_export_uses_640_fp16_on_the_gpu_and_removes_its_onnx(export_files, capsys):
    assert run_export() == 0
    assert FakeExportYolo.kwargs == {"format": "engine", "imgsz": 640, "quantize": 16, "device": 0, "batch": 1,
                                     "dynamic": False, "simplify": True}
    assert settings.ENGINE_PATH.exists() and not export_files.with_suffix(".onnx").exists()
    assert "Motor listo" in capsys.readouterr().out


def test_export_keeps_an_onnx_that_was_already_there(export_files):
    export_files.with_suffix(".onnx").write_bytes(b"de antes")
    assert run_export() == 0 and export_files.with_suffix(".onnx").exists()


def test_export_on_this_windows_pc_does_nothing(capsys):
    assert exportar_tensorrt.main([]) == 1
    assert not settings.ENGINE_PATH.exists()


# --- medicion de fps ---

def test_summary_uses_one_second_windows_for_the_minimum():
    result = medir_fps.summarize([30.0, 31.0, 12.0, 29.0], frames=102, seconds=4.0)
    assert result["fps_promedio"] == 25.5 and result["fps_minimo"] == 12.0 and result["fps_maximo"] == 31.0


def test_measure_reads_the_video_in_memory_and_saves_nothing(tmp_path, monkeypatch):
    video = settings.BASE_DIR / "data" / "videos" / "demo_aves_v2.mp4"
    if not video.exists():
        pytest.skip("falta el video de prueba")
    monkeypatch.chdir(tmp_path)

    class FakeDetector:
        calls = 0

        def detect(self, frame):
            FakeDetector.calls += 1
            return []

    result = medir_fps.measure(FakeDetector(), video, seconds=1.5, report_every=10, out=lambda text: None)
    assert result["resolucion"] == "1280x720" and result["cuadros"] == FakeDetector.calls > 0
    assert list(tmp_path.iterdir()) == []


def test_measure_reports_an_unopenable_source_without_its_address(capsys):
    class Detector:
        device = "cpu"

    code = medir_fps.main(["--origen", "rtsp://usuario:clave@127.0.0.1:9/no", "--segundos", "1"],
                          detector_loader=lambda path: Detector())
    err = capsys.readouterr().err
    assert code == 1 and "clave" not in err and "127.0.0.1" not in err
