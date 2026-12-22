import os
import shutil
import subprocess
import sys
import time

import pytest

from backend import instancia
from backend.procesos import kill_tree
from config import settings


def start_process(*marker):
    # un proceso que solo espera, con scripts.supervisor en su linea de comandos si se pide
    return subprocess.Popen([sys.executable, "-c", "import time; time.sleep(120)", *marker])


@pytest.fixture
def fake_supervisor():
    process = start_process(instancia.SUPERVISOR_MODULE)
    yield process.pid
    kill_tree(process.pid)


@pytest.fixture
def dead_pid():
    process = subprocess.Popen([sys.executable, "-c", "pass", instancia.SUPERVISOR_MODULE])
    process.wait(timeout=60)
    time.sleep(0.5)
    return process.pid


def test_acquire_writes_this_pid_and_release_removes_it(tmp_path):
    lock = tmp_path / "datos" / instancia.LOCK_NAME
    assert instancia.acquire(lock)
    assert lock.read_text(encoding="ascii") == str(os.getpid())
    instancia.release(lock)
    assert not lock.exists()


def test_a_second_supervisor_is_refused_while_the_first_is_alive(tmp_path, fake_supervisor):
    lock = tmp_path / instancia.LOCK_NAME
    lock.write_text(str(fake_supervisor), encoding="ascii")
    assert instancia.running_supervisor(lock) == fake_supervisor
    assert not instancia.acquire(lock)
    assert lock.read_text(encoding="ascii") == str(fake_supervisor)


def test_an_old_lock_with_a_dead_pid_is_replaced(tmp_path, dead_pid):
    lock = tmp_path / instancia.LOCK_NAME
    lock.write_text(str(dead_pid), encoding="ascii")
    assert instancia.running_supervisor(lock) is None
    assert instancia.acquire(lock)
    assert lock.read_text(encoding="ascii") == str(os.getpid())


def test_a_reused_pid_that_is_not_a_supervisor_does_not_block(tmp_path):
    other = start_process()
    try:
        lock = tmp_path / instancia.LOCK_NAME
        lock.write_text(str(other.pid), encoding="ascii")
        assert instancia.acquire(lock)
    finally:
        kill_tree(other.pid)


def test_a_damaged_lock_is_replaced_and_release_keeps_a_foreign_lock(tmp_path):
    lock = tmp_path / instancia.LOCK_NAME
    lock.write_text("no es un pid", encoding="ascii")
    assert instancia.acquire(lock)
    lock.write_text("999999", encoding="ascii")
    instancia.release(lock)
    assert lock.read_text(encoding="ascii") == "999999"


@pytest.fixture(autouse=True)
def no_leftover_processes(tmp_path):
    # si algo arranca de verdad un supervisor o un servidor con esta carpeta de datos, se cierra al terminar la prueba
    import psutil

    yield
    for process in psutil.process_iter(["cmdline"]):
        try:
            if any(module in " ".join(process.info["cmdline"] or []) for module in ("scripts.supervisor", "scripts.iniciar_servidor")):
                if str(tmp_path) in process.environ().get(settings.DATA_DIR_ENV, ""):
                    kill_tree(process.pid)
        except (psutil.Error, OSError):
            pass


def env_with_data(folder, **extra):
    # siempre con una copia de la base, nunca la del proyecto
    base = folder.parent / "base_copia.db"
    if not base.exists():
        shutil.copy2(settings.BASE_DIR / "data" / "dexservatorio.db", base)
    env = {**os.environ, settings.DATA_DIR_ENV: str(folder), "DEXSERVATORIO_SIN_NAVEGADOR": "1",
           settings.DB_PATH_ENV: str(base), "PYTHONIOENCODING": "utf-8", **extra}
    env.pop("NoDefaultCurrentDirectoryInExePath", None)
    return env


def test_the_second_supervisor_exits_at_once_without_starting_a_server(tmp_path, fake_supervisor):
    data = tmp_path / "datos"
    data.mkdir()
    (data / instancia.LOCK_NAME).write_text(str(fake_supervisor), encoding="ascii")
    started = time.monotonic()
    try:
        result = subprocess.run([sys.executable, "-m", "scripts.supervisor"], cwd=settings.BASE_DIR,
                                env=env_with_data(data), capture_output=True, text=True, encoding="utf-8", timeout=30)
    except subprocess.TimeoutExpired:
        pytest.fail("el segundo supervisor no salio, arranco otro servidor")
    assert result.returncode == 0 and time.monotonic() - started < 30
    assert instancia.ALREADY_RUNNING in result.stdout
    log = (data / "logs" / "supervisor.log").read_text(encoding="utf-8")
    # en el log la direccion aparece oculta, como todas
    assert "La demo ya está corriendo" in log and "Servidor iniciado" not in log
    assert (data / instancia.LOCK_NAME).read_text(encoding="ascii") == str(fake_supervisor)


def test_port_check_says_the_demo_is_starting_while_the_port_is_still_free(tmp_path, fake_supervisor):
    from scripts.revisar_arranque import port_open

    if port_open(settings.HOST, settings.PORT):
        pytest.skip("el puerto ya esta en uso")
    data = tmp_path / "datos"
    data.mkdir()
    (data / instancia.LOCK_NAME).write_text(str(fake_supervisor), encoding="ascii")
    result = subprocess.run([sys.executable, "-m", "scripts.revisar_arranque", "puerto"], cwd=settings.BASE_DIR,
                            env=env_with_data(data), capture_output=True, text=True, encoding="utf-8", timeout=60)
    assert result.returncode == 4 and instancia.ALREADY_RUNNING in result.stdout


def test_double_start_the_demo_bat_does_not_start_another_supervisor(tmp_path, fake_supervisor):
    from scripts.revisar_arranque import port_open

    if port_open(settings.HOST, settings.PORT):
        pytest.skip("el puerto ya esta en uso")
    data = tmp_path / "datos"
    data.mkdir()
    (data / instancia.LOCK_NAME).write_text(str(fake_supervisor), encoding="ascii")
    env = env_with_data(data)
    # con la salida en un archivo, el supervisor que se arrancara por error no deja la prueba esperando
    out = tmp_path / "salida.txt"
    with open(out, "wb") as handle:
        code = subprocess.run(["cmd", "/c", str(settings.BASE_DIR / "iniciar_demo.bat")], cwd=settings.BASE_DIR, env=env,
                              stdout=handle, stderr=subprocess.STDOUT, stdin=subprocess.DEVNULL, timeout=300).returncode
    result = subprocess.CompletedProcess([], code, out.read_text(encoding="utf-8", errors="replace"), "")
    assert result.returncode == 0, result.stdout
    assert "La demo ya est" in result.stdout and "Iniciando el supervisor" not in result.stdout
    assert not (data / "logs").exists()


def test_cleaner_refuses_with_a_live_supervisor_even_if_the_port_is_free(tmp_path, fake_supervisor):
    from scripts.revisar_arranque import port_open

    if port_open(settings.HOST, settings.PORT):
        pytest.skip("el puerto ya esta en uso")
    data = tmp_path / "datos"
    (data / "logs").mkdir(parents=True)
    (data / instancia.LOCK_NAME).write_text(str(fake_supervisor), encoding="ascii")
    result = subprocess.run(["cmd", "/c", str(settings.BASE_DIR / "limpiar_demo.bat")], cwd=settings.BASE_DIR,
                            env=env_with_data(data), input="SI\n\n", capture_output=True, text=True, timeout=120)
    assert result.returncode == 1 and "La demostracion esta corriendo" in result.stdout
    assert (data / "logs").is_dir()
