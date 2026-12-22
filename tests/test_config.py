import os
import subprocess
import sys
from pathlib import Path

import pytest

from config import settings


def test_constant_values():
    assert settings.CONFIDENCE_THRESHOLD == 0.70
    assert settings.SIGHTING_WINDOW_SECONDS == 300
    assert settings.ROTATION_SECONDS == 20
    assert settings.CAMERA_RETRY_SECONDS == 3
    assert settings.DETECTION_HOLD_SECONDS == 2.0
    assert settings.DEFAULT_IMAGE_SIZE == 640
    assert settings.CAMERA_READ_TIMEOUT_SECONDS == 5
    assert settings.FILE_DEFAULT_FPS == 25
    assert settings.VIDEO_SOURCE_ENV == "DEXSERVATORIO_VIDEO_SOURCE"
    assert settings.HOST == "127.0.0.1"
    assert settings.PORT == 8000
    assert settings.HEALTH_STARTUP_GRACE_SECONDS == 60
    assert settings.HEALTH_CHECK_INTERVAL_SECONDS == 15
    assert settings.HEALTH_FAILURES_TO_RESTART == 3
    assert settings.RESTART_BACKOFF_SECONDS == (5, 10, 30, 60)
    assert settings.CONFIG_ERROR_WAIT_SECONDS == 300
    assert settings.CONFIG_ERROR_EXIT_CODE == 2
    assert settings.KIOSK_POLL_SECONDS == 2
    assert settings.KIOSK_RELAUNCH_SECONDS == 5


def test_device_is_auto_by_default():
    assert settings.DEVICE == "auto"


def test_paths_are_inside_project():
    assert settings.MODEL_PATH.is_relative_to(settings.BASE_DIR)
    # La ruta por defecto, sin importar si hoy hay una variable definida en la consola
    default_db = settings.resolve_db_path({})
    assert default_db.is_relative_to(settings.BASE_DIR)
    assert settings.MODEL_PATH.name == "modelo_aves_humedal.pt"
    assert default_db.name == "dexservatorio.db"
    assert settings.ULTRALYTICS_CONFIG_DIR.is_relative_to(settings.BASE_DIR / "data")


def test_base_dir_is_repository_root():
    assert (settings.BASE_DIR / "pytest.ini").is_file()


def test_no_absolute_path_written_in_source():
    # BASE_DIR se calcula en ejecución, no debe aparecer escrita en el archivo
    source = Path(settings.__file__).read_text(encoding="utf-8")
    assert str(settings.BASE_DIR) not in source


# --- carpeta de datos del usuario ---

def test_data_dir_defaults_to_local_app_data(tmp_path):
    assert settings.resolve_user_data_dir({"LOCALAPPDATA": str(tmp_path)}) == tmp_path / "Dexservatorio"


def test_data_dir_variable_name():
    assert settings.DATA_DIR_ENV == "DEXSERVATORIO_DATOS"


def test_data_dir_without_local_app_data_falls_back_to_the_repository_data_folder():
    assert settings.resolve_user_data_dir({}) == settings.BASE_DIR / "data" / "Dexservatorio"


def test_data_dir_variable_is_used_as_is(tmp_path):
    environ = {"LOCALAPPDATA": str(tmp_path / "otro"), settings.DATA_DIR_ENV: str(tmp_path / "discos" / "datos")}
    assert settings.resolve_user_data_dir(environ) == tmp_path / "discos" / "datos"


@pytest.mark.parametrize("value", ["", "   "])
def test_empty_data_dir_variable_is_ignored(tmp_path, value):
    environ = {"LOCALAPPDATA": str(tmp_path), settings.DATA_DIR_ENV: value}
    assert settings.resolve_user_data_dir(environ) == tmp_path / "Dexservatorio"


def test_relative_data_dir_is_counted_from_the_repository_root():
    assert settings.resolve_user_data_dir({settings.DATA_DIR_ENV: "mis_datos"}) == settings.BASE_DIR / "mis_datos"


def test_data_dir_variable_expands_environment_variables(tmp_path, monkeypatch):
    monkeypatch.setenv("BASE_DE_PRUEBA", str(tmp_path))
    value = os.path.join("%BASE_DE_PRUEBA%", "datos")
    assert settings.resolve_user_data_dir({settings.DATA_DIR_ENV: value}) == tmp_path / "datos"


def test_every_user_path_follows_the_data_dir_in_a_real_process(tmp_path):
    code = (
        "from config import settings\n"
        "print(settings.USER_DATA_DIR)\nprint(settings.ENCRYPTED_SOURCE_PATH)\nprint(settings.KIOSK_PROFILE_DIR)"
    )
    env = {**os.environ, settings.DATA_DIR_ENV: str(tmp_path / "datos")}
    result = subprocess.run([sys.executable, "-c", code], cwd=settings.BASE_DIR, env=env, capture_output=True,
                            text=True)
    folder, origin, profile = (Path(line) for line in result.stdout.split("\n") if line.strip())
    assert folder == tmp_path / "datos"
    assert origin == folder / "origen.bin" and profile == folder / "navegador"


# --- ruta de la base de avistamientos ---

def test_db_path_variable_name_is_its_own_and_not_the_data_dir_one():
    assert settings.DB_PATH_ENV == "DEXSERVATORIO_BD" and settings.DB_PATH_ENV != settings.DATA_DIR_ENV


def test_db_path_defaults_to_the_data_folder_of_the_repository():
    assert settings.resolve_db_path({}) == settings.BASE_DIR / "data" / "dexservatorio.db"


def test_db_path_does_not_follow_the_data_dir_variable(tmp_path):
    assert settings.resolve_db_path({settings.DATA_DIR_ENV: str(tmp_path)}) == settings.resolve_db_path({})


def test_db_path_variable_is_used_as_is(tmp_path):
    assert settings.resolve_db_path({settings.DB_PATH_ENV: str(tmp_path / "copia.db")}) == tmp_path / "copia.db"


@pytest.mark.parametrize("value", ["", "   "])
def test_empty_db_path_variable_is_ignored(value):
    assert settings.resolve_db_path({settings.DB_PATH_ENV: value}) == settings.resolve_db_path({})


def test_relative_db_path_is_counted_from_the_repository_root():
    assert settings.resolve_db_path({settings.DB_PATH_ENV: "copia.db"}) == settings.BASE_DIR / "copia.db"


def test_db_path_variable_expands_environment_variables(tmp_path, monkeypatch):
    monkeypatch.setenv("BASE_DE_PRUEBA", str(tmp_path))
    value = os.path.join("%BASE_DE_PRUEBA%", "copia.db")
    assert settings.resolve_db_path({settings.DB_PATH_ENV: value}) == tmp_path / "copia.db"


def test_db_path_follows_the_variable_in_a_real_process(tmp_path):
    env = {**os.environ, settings.DB_PATH_ENV: str(tmp_path / "copia.db")}
    result = subprocess.run([sys.executable, "-c", "from config import settings; print(settings.DB_PATH)"],
                            cwd=settings.BASE_DIR, env=env, capture_output=True, text=True)
    assert Path(result.stdout.strip()) == tmp_path / "copia.db"


@pytest.mark.parametrize("value, expected", [
    ("1", True), ("true", True), ("TRUE", True), ("si", True), ("sí", True), (" 1 ", True),
    ("0", False), ("", False), ("no", False), ("false", False), ("cualquier cosa", False),
])
def test_debug_boxes_flag_reads_the_variable(value, expected):
    assert settings.resolve_debug_boxes({settings.DEBUG_BOXES_ENV: value}) is expected


@pytest.mark.parametrize("value, expected", [
    ("1", "0.0.0.0"), ("true", "0.0.0.0"), ("si", "0.0.0.0"),
    ("0", "127.0.0.1"), ("", "127.0.0.1"), ("no", "127.0.0.1"), ("abierto", "127.0.0.1"),
])
def test_the_server_listens_on_the_network_only_with_the_explicit_variable(value, expected):
    assert settings.resolve_listen_host({settings.NETWORK_ENV: value}) == expected


def test_the_server_listens_only_locally_by_default():
    assert settings.resolve_listen_host({}) == "127.0.0.1" == settings.HOST
    assert settings.NETWORK_ENV == "DEXSERVATORIO_RED"


def test_listen_host_follows_the_variable_in_a_real_process():
    import subprocess
    import sys
    code = "from config import settings; print(settings.LISTEN_HOST)"
    base = {key: value for key, value in os.environ.items() if key != settings.NETWORK_ENV}
    off = subprocess.run([sys.executable, "-c", code], cwd=settings.BASE_DIR, env=base, capture_output=True, text=True)
    on = subprocess.run([sys.executable, "-c", code], cwd=settings.BASE_DIR, env={**base, settings.NETWORK_ENV: "1"},
                        capture_output=True, text=True)
    assert off.stdout.strip() == "127.0.0.1" and on.stdout.strip() == "0.0.0.0"


def test_debug_boxes_flag_is_off_when_the_variable_is_missing():
    assert settings.resolve_debug_boxes({}) is False


def test_task_script_reads_the_data_folder_from_the_same_variable():
    text = (settings.BASE_DIR / "scripts" / "instalar_tarea.ps1").read_text(encoding="utf-8-sig")
    assert "DEXSERVATORIO_DATOS" in text and "Join-Path $datos 'origen.bin'" in text
    assert "Join-Path $env:LOCALAPPDATA 'Dexservatorio\\origen.bin'" not in text


# --- tamaño de análisis (imgsz) ---

def test_image_size_defaults_to_the_trained_size():
    assert settings.resolve_image_size({}) == (640, None)


@pytest.mark.parametrize("value", ["", "   "])
def test_empty_image_size_variable_uses_the_default(value):
    assert settings.resolve_image_size({settings.IMAGE_SIZE_ENV: value}) == (640, None)


@pytest.mark.parametrize("value", ["320", "640", "800", "1280", "1536", "1920", "2048", " 1280 "])
def test_valid_image_size_is_used_as_is(value):
    assert settings.resolve_image_size({settings.IMAGE_SIZE_ENV: value}) == (int(value), None)


@pytest.mark.parametrize("value", ["abc", "640.5", "1000", "100", "0", "-640", "352a", "2080", "4096"])
def test_invalid_image_size_gives_an_error_and_is_never_corrected(value):
    size, error = settings.resolve_image_size({settings.IMAGE_SIZE_ENV: value})
    assert error is not None and settings.IMAGE_SIZE_ENV in error and "320" in error and "2048" in error
    assert size == settings.DEFAULT_IMAGE_SIZE


def test_confidence_stays_at_070_whatever_the_image_size():
    assert settings.CONFIDENCE_THRESHOLD == 0.70
    assert settings.resolve_image_size({settings.IMAGE_SIZE_ENV: "1280"})[0] == 1280
    assert settings.CONFIDENCE_THRESHOLD == 0.70



# --- tiempo por ficha (DEXSERVATORIO_ROTACION) ---

def test_rotation_defaults_to_20_seconds():
    assert settings.resolve_rotation({}) == (20, None)


@pytest.mark.parametrize("value", ["", "   "])
def test_empty_rotation_variable_uses_the_default(value):
    assert settings.resolve_rotation({settings.ROTATION_ENV: value}) == (20, None)


@pytest.mark.parametrize("value,expected", [("5", 5), ("10", 10), ("60", 60), (" 15 ", 15), ("7.5", 7.5), ("10.0", 10)])
def test_valid_rotation_is_used_as_is(value, expected):
    seconds, error = settings.resolve_rotation({settings.ROTATION_ENV: value})
    assert error is None and seconds == expected


@pytest.mark.parametrize("value", ["abc", "4", "4.9", "61", "0", "-10", "7,5", "10s", "nan", "inf", "-inf"])
def test_invalid_rotation_gives_an_error_and_is_never_corrected(value):
    seconds, error = settings.resolve_rotation({settings.ROTATION_ENV: value})
    assert error is not None and settings.ROTATION_ENV in error and "5" in error and "60" in error
    assert seconds == settings.DEFAULT_ROTATION_SECONDS


def test_rotation_limits_are_5_and_60():
    assert (settings.ROTATION_MIN_SECONDS, settings.ROTATION_MAX_SECONDS) == (5, 60)
