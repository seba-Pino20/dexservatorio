import ctypes
import logging
import re
import sys
from logging.handlers import RotatingFileHandler
from pathlib import Path

try:
    from ctypes import wintypes
    _DWORD, _LARGE_INTEGER = wintypes.DWORD, wintypes.LARGE_INTEGER
except (ImportError, ValueError):
    # fuera de windows, en algunas versiones de python este modulo no se puede importar, solo hacen falta los tamanos
    wintypes = None
    _DWORD, _LARGE_INTEGER = ctypes.c_uint32, ctypes.c_int64

from config import settings

CREATE_SUSPENDED = 0x00000004
JOB_OBJECT_LIMIT_KILL_ON_JOB_CLOSE = 0x00002000
JOB_OBJECT_EXTENDED_LIMIT_INFORMATION = 9
PROCESS_SET_QUOTA = 0x0100
PROCESS_TERMINATE = 0x0001

URL_PATTERN = re.compile(r"(?i)\b(?:https?|rtsps?)://\S+")
HIDDEN_URL = "<url oculta>"
LOG_FORMAT = "%(asctime)s %(levelname)s %(name)s %(message)s"


def scrub_urls(text):
    # los logs no deben llevar direcciones de video, ni siquiera con la clave oculta
    return URL_PATTERN.sub(HIDDEN_URL, text)


class ScrubFormatter(logging.Formatter):
    # limpia el texto final, incluidos los errores con traza
    def format(self, record):
        return scrub_urls(super().format(record))


def configure_logging(name, log_dir=None):
    # archivo con rotacion en la carpeta de datos del usuario y salida por consola
    folder = Path(log_dir) if log_dir else settings.USER_DATA_DIR / "logs"
    folder.mkdir(parents=True, exist_ok=True)
    file_handler = RotatingFileHandler(
        folder / f"{name}.log", maxBytes=settings.LOG_MAX_BYTES, backupCount=settings.LOG_BACKUPS, encoding="utf-8"
    )
    handlers = [file_handler]
    # con pythonw, sin ventana, no hay consola donde escribir
    if sys.stderr is not None:
        handlers.append(logging.StreamHandler())
    root = logging.getLogger()
    root.setLevel(logging.INFO)
    for handler in handlers:
        handler.setFormatter(ScrubFormatter(LOG_FORMAT))
        root.addHandler(handler)
    return handlers


class _IoCounters(ctypes.Structure):
    _fields_ = [(name, ctypes.c_ulonglong) for name in (
        "ReadOperationCount", "WriteOperationCount", "OtherOperationCount",
        "ReadTransferCount", "WriteTransferCount", "OtherTransferCount")]


class _BasicLimits(ctypes.Structure):
    _fields_ = [
        ("PerProcessUserTimeLimit", _LARGE_INTEGER), ("PerJobUserTimeLimit", _LARGE_INTEGER),
        ("LimitFlags", _DWORD), ("MinimumWorkingSetSize", ctypes.c_size_t),
        ("MaximumWorkingSetSize", ctypes.c_size_t), ("ActiveProcessLimit", _DWORD),
        ("Affinity", ctypes.c_size_t), ("PriorityClass", _DWORD), ("SchedulingClass", _DWORD),
    ]


class _ExtendedLimits(ctypes.Structure):
    _fields_ = [
        ("BasicLimitInformation", _BasicLimits), ("IoInfo", _IoCounters), ("ProcessMemoryLimit", ctypes.c_size_t),
        ("JobMemoryLimit", ctypes.c_size_t), ("PeakProcessMemoryUsed", ctypes.c_size_t),
        ("PeakJobMemoryUsed", ctypes.c_size_t),
    ]


class KillOnCloseJob:
    # grupo de windows, cuando el proceso dueno termina, incluso a la fuerza, windows termina todo lo que esta
    # dentro, asi el servidor no queda huerfano ocupando el puerto
    def __init__(self):
        if sys.platform != "win32":
            raise OSError("Los grupos de procesos de Windows solo existen en Windows")
        kernel32 = ctypes.WinDLL("kernel32", use_last_error=True)
        kernel32.CreateJobObjectW.argtypes = [ctypes.c_void_p, wintypes.LPCWSTR]
        kernel32.CreateJobObjectW.restype = wintypes.HANDLE
        kernel32.SetInformationJobObject.argtypes = [wintypes.HANDLE, ctypes.c_int, ctypes.c_void_p, wintypes.DWORD]
        kernel32.AssignProcessToJobObject.argtypes = [wintypes.HANDLE, wintypes.HANDLE]
        kernel32.OpenProcess.argtypes = [wintypes.DWORD, wintypes.BOOL, wintypes.DWORD]
        kernel32.OpenProcess.restype = wintypes.HANDLE
        kernel32.CloseHandle.argtypes = [wintypes.HANDLE]
        self._kernel32 = kernel32
        self._handle = kernel32.CreateJobObjectW(None, None)
        if not self._handle:
            raise ctypes.WinError(ctypes.get_last_error())
        limits = _ExtendedLimits()
        limits.BasicLimitInformation.LimitFlags = JOB_OBJECT_LIMIT_KILL_ON_JOB_CLOSE
        if not kernel32.SetInformationJobObject(
                self._handle, JOB_OBJECT_EXTENDED_LIMIT_INFORMATION, ctypes.byref(limits), ctypes.sizeof(limits)):
            raise ctypes.WinError(ctypes.get_last_error())

    def add(self, pid):
        # los procesos que ese proceso cree despues tambien quedan dentro del grupo
        process = self._kernel32.OpenProcess(PROCESS_SET_QUOTA | PROCESS_TERMINATE, False, pid)
        if not process:
            raise ctypes.WinError(ctypes.get_last_error())
        try:
            if not self._kernel32.AssignProcessToJobObject(self._handle, process):
                raise ctypes.WinError(ctypes.get_last_error())
        finally:
            self._kernel32.CloseHandle(process)

    def close(self):
        if self._handle:
            self._kernel32.CloseHandle(self._handle)
            self._handle = None


PR_SET_PDEATHSIG = 1


def die_with_parent():
    # se ejecuta en el proceso hijo antes de arrancar, en linux, si el padre muere, incluso a la fuerza, el
    # sistema le manda sigkill al hijo, asi el servidor no queda huerfano ocupando el puerto
    import signal

    libc = ctypes.CDLL("libc.so.6", use_errno=True)
    if libc.prctl(PR_SET_PDEATHSIG, signal.SIGKILL, 0, 0, 0) != 0:
        raise OSError(ctypes.get_errno(), "No se pudo atar el servidor al supervisor")


def child_options(system=None):
    # opciones extra de subprocess para el servidor segun el sistema, en windows se usa el grupo de procesos
    if (system or sys.platform).startswith("linux"):
        return {"preexec_fn": die_with_parent}
    return {}


def resume_process(pid):
    # psutil se importa aqui, asi el lanzador del navegador corre con el python del sistema, sin paquetes extra
    import psutil

    psutil.Process(pid).resume()


def kill_tree(pid, timeout=settings.PROCESS_KILL_TIMEOUT_SECONDS):
    # el servidor arranca desde un lanzador que crea otro proceso, hay que terminar todo el arbol
    import psutil

    try:
        parent = psutil.Process(pid)
    except psutil.NoSuchProcess:
        return
    processes = parent.children(recursive=True) + [parent]
    for process in processes:
        try:
            process.kill()
        except psutil.NoSuchProcess:
            pass
    psutil.wait_procs(processes, timeout=timeout)
