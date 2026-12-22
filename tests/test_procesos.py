import logging
import subprocess
import sys
import time

import psutil
import pytest

from backend import procesos
from backend.procesos import (
    CREATE_SUSPENDED, KillOnCloseJob, ScrubFormatter, configure_logging, kill_tree, resume_process, scrub_urls,
)
from config import settings

SECRET_URL = "http://usuario:clave99@camara.test:8080/video?password=otra"


@pytest.mark.parametrize("text", [
    f"Video disponible: http {SECRET_URL}",
    "origen rtsp://admin:clave99@camara.test/stream listo",
    "Se perdió la señal: HTTPS://camara.test/video",
    "RTSP://camara.test/stream",
])
def test_urls_are_hidden(text):
    cleaned = scrub_urls(text)
    assert "camara.test" not in cleaned and "clave99" not in cleaned
    assert procesos.HIDDEN_URL in cleaned


def test_text_without_urls_is_unchanged():
    text = "Servidor iniciado (pid 123), origen: data/videos/demo_aves_v2.mp4"
    assert scrub_urls(text) == text


def test_several_urls_in_one_line_are_all_hidden():
    cleaned = scrub_urls("a http://uno.test/x b rtsp://dos.test/y c")
    assert cleaned == f"a {procesos.HIDDEN_URL} b {procesos.HIDDEN_URL} c"


def test_formatter_hides_urls_in_messages_and_in_tracebacks():
    formatter = ScrubFormatter("%(message)s")
    try:
        raise RuntimeError(f"fallo con {SECRET_URL}")
    except RuntimeError:
        import sys
        record = logging.LogRecord("x", logging.ERROR, __file__, 1, "origen %s", (SECRET_URL,), sys.exc_info())
    text = formatter.format(record)
    assert "clave99" not in text and "camara.test" not in text
    assert procesos.HIDDEN_URL in text and "RuntimeError" in text


def test_log_file_is_created_and_never_contains_urls(tmp_path):
    handlers = configure_logging("prueba", log_dir=tmp_path / "logs")
    try:
        logging.getLogger("prueba").warning("Video: %s", SECRET_URL)
        logging.getLogger("prueba").info("Sin direcciones")
        for handler in handlers:
            handler.flush()
    finally:
        for handler in handlers:
            logging.getLogger().removeHandler(handler)
            handler.close()
    text = (tmp_path / "logs" / "prueba.log").read_text(encoding="utf-8")
    assert "clave99" not in text and "camara.test" not in text
    assert "Sin direcciones" in text and procesos.HIDDEN_URL in text


def test_default_log_folder_is_inside_the_data_dir(tmp_path, monkeypatch):
    monkeypatch.setattr(settings, "USER_DATA_DIR", tmp_path / "datos")
    handlers = configure_logging("en_datos")
    try:
        logging.getLogger("en_datos").warning("mensaje")
    finally:
        for handler in handlers:
            logging.getLogger().removeHandler(handler)
            handler.close()
    assert (tmp_path / "datos" / "logs" / "en_datos.log").is_file()


def test_logging_works_without_a_console(tmp_path, monkeypatch):
    # pythonw no tiene stderr: solo debe quedar el archivo
    monkeypatch.setattr(sys, "stderr", None)
    handlers = configure_logging("sin_consola", log_dir=tmp_path)
    try:
        assert [type(handler).__name__ for handler in handlers] == ["RotatingFileHandler"]
        logging.getLogger("sin_consola").info("mensaje de prueba")
        for handler in handlers:
            handler.flush()
    finally:
        for handler in handlers:
            logging.getLogger().removeHandler(handler)
            handler.close()
    assert "mensaje de prueba" in (tmp_path / "sin_consola.log").read_text(encoding="utf-8")


class FakeProcess:
    def __init__(self, pid, children=(), exists=True, killed=None):
        self.pid = pid
        self._children = list(children)
        self._exists = exists
        self._killed = killed

    def children(self, recursive=False):
        return list(self._children)

    def kill(self):
        if not self._exists:
            raise psutil.NoSuchProcess(self.pid)
        self._killed.append(self.pid)


def test_kill_tree_ends_children_and_parent(monkeypatch):
    killed = []
    children = [FakeProcess(11, killed=killed), FakeProcess(12, killed=killed)]
    monkeypatch.setattr(psutil, "Process", lambda pid: FakeProcess(pid, children, killed=killed))
    waited = {}
    monkeypatch.setattr(psutil, "wait_procs", lambda procs, timeout: waited.update(count=len(procs), timeout=timeout))
    kill_tree(10, timeout=7)
    assert sorted(killed) == [10, 11, 12]
    assert waited == {"count": 3, "timeout": 7}


def test_kill_tree_ignores_a_process_that_no_longer_exists(monkeypatch):
    def missing(pid):
        raise psutil.NoSuchProcess(pid)

    waited = []
    monkeypatch.setattr(psutil, "Process", missing)
    monkeypatch.setattr(psutil, "wait_procs", lambda procs, timeout: waited.append(procs))
    # sin proceso no hay nada que terminar ni que esperar
    assert kill_tree(99) is None
    assert waited == []


def test_kill_tree_ignores_a_child_that_ended_meanwhile(monkeypatch):
    killed = []
    children = [FakeProcess(11, exists=False, killed=killed)]
    monkeypatch.setattr(psutil, "Process", lambda pid: FakeProcess(pid, children, killed=killed))
    monkeypatch.setattr(psutil, "wait_procs", lambda procs, timeout: None)
    kill_tree(10)
    assert killed == [10]


# --- grupo de cierre automático con procesos reales (solo Windows) ---

windows_only = pytest.mark.skipif(sys.platform != "win32", reason="Los grupos de procesos son de Windows")
NO_WINDOW = 0x08000000
SLEEPER = "import time; time.sleep(60)"
PARENT_WITH_CHILD = (
    "import subprocess, sys, time\n"
    f"subprocess.Popen([sys.executable, '-c', {SLEEPER!r}])\n"
    "time.sleep(60)\n"
)
OWNER = (
    "import subprocess, sys, time\n"
    "from backend.procesos import CREATE_SUSPENDED, KillOnCloseJob, resume_process\n"
    "job = KillOnCloseJob()\n"
    f"child = subprocess.Popen([sys.executable, '-c', {SLEEPER!r}], creationflags=CREATE_SUSPENDED | 0x08000000)\n"
    "job.add(child.pid)\n"
    "resume_process(child.pid)\n"
    "print(child.pid, flush=True)\n"
    "time.sleep(60)\n"
)


def wait_until(condition, seconds=8.0):
    end = time.monotonic() + seconds
    while time.monotonic() < end:
        if condition():
            return True
        time.sleep(0.1)
    return False


def tree_of(pid):
    root = psutil.Process(pid)
    return [root] + root.children(recursive=True)


@windows_only
def test_closing_the_group_ends_the_process_and_everything_it_created():
    job = KillOnCloseJob()
    parent = subprocess.Popen([sys.executable, "-c", PARENT_WITH_CHILD],
                              creationflags=CREATE_SUSPENDED | NO_WINDOW)
    try:
        job.add(parent.pid)
        resume_process(parent.pid)
        assert wait_until(lambda: len(tree_of(parent.pid)) >= 4)
        tree = tree_of(parent.pid)
        assert all(process.is_running() for process in tree)
        job.close()
        assert wait_until(lambda: not any(psutil.pid_exists(process.pid) for process in tree))
    finally:
        job.close()
        kill_tree(parent.pid)


@windows_only
def test_when_the_owner_is_killed_abruptly_its_group_ends_too():
    owner = subprocess.Popen([sys.executable, "-c", OWNER], cwd=settings.BASE_DIR, stdout=subprocess.PIPE,
                             text=True, creationflags=NO_WINDOW)
    try:
        child_pid = int(owner.stdout.readline())
        assert wait_until(lambda: len(tree_of(child_pid)) >= 2)
        group = tree_of(child_pid)
        # Se matan solo los dos procesos del dueño (el lanzador y el intérprete), no el grupo
        stub = psutil.Process(owner.pid)
        real_owner = [c for c in stub.children() if c.pid != child_pid][0]
        real_owner.kill()
        stub.kill()
        assert wait_until(lambda: not any(psutil.pid_exists(process.pid) for process in group))
    finally:
        kill_tree(owner.pid)


@windows_only
def test_adding_a_missing_process_to_the_group_fails_with_an_error():
    job = KillOnCloseJob()
    try:
        with pytest.raises(OSError):
            job.add(4_000_000)
    finally:
        job.close()


def test_resume_process_uses_psutil(monkeypatch):
    resumed = []

    class Fake:
        def __init__(self, pid):
            self.pid = pid

        def resume(self):
            resumed.append(self.pid)

    monkeypatch.setattr(psutil, "Process", Fake)
    resume_process(77)
    assert resumed == [77]
