import os

from config import settings

# una sola demostracion a la vez, el supervisor deja su pid en un archivo de bloqueo de la carpeta de datos
# sin esto, un doble clic dejaba un segundo supervisor que cargaba el modelo una y otra vez con el puerto ocupado

LOCK_NAME = "supervisor.lock"
SUPERVISOR_MODULE = "scripts.supervisor"
ALREADY_RUNNING = "La demo ya está corriendo. Espera unos 20 segundos y abre http://localhost:8000"


def lock_path():
    return settings.USER_DATA_DIR / LOCK_NAME


def is_supervisor(pid):
    # el pid debe existir y ser un supervisor, un pid viejo puede haberlo tomado otro programa
    try:
        import psutil

        return SUPERVISOR_MODULE in psutil.Process(pid).cmdline()
    except Exception:
        return False


def running_supervisor(path=None, alive=is_supervisor):
    # pid del supervisor que tiene el bloqueo, o none si no hay bloqueo o su proceso ya no existe
    try:
        pid = int((path or lock_path()).read_text(encoding="ascii").strip())
    except (OSError, ValueError):
        return None
    if pid == os.getpid() or not alive(pid):
        return None
    return pid


def acquire(path=None, alive=is_supervisor):
    # crea el bloqueo con este pid, devuelve false si ya hay otro supervisor vivo
    path = path or lock_path()
    path.parent.mkdir(parents=True, exist_ok=True)
    for _ in range(2):
        try:
            handle = os.open(path, os.O_CREAT | os.O_EXCL | os.O_WRONLY)
        except FileExistsError:
            if running_supervisor(path, alive) is not None:
                return False
            # bloqueo viejo de un supervisor que ya no existe, por ejemplo cerrado con detener_demo
            try:
                path.unlink()
            except FileNotFoundError:
                pass
            continue
        with os.fdopen(handle, "w", encoding="ascii") as lock:
            lock.write(str(os.getpid()))
        return True
    return False


def release(path=None):
    # solo se borra el bloqueo propio
    path = path or lock_path()
    try:
        if int(path.read_text(encoding="ascii").strip()) == os.getpid():
            path.unlink()
    except (OSError, ValueError):
        pass
