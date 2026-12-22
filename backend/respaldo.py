import hashlib
import json
import shutil
import sqlite3
import sys
import threading
import time
from datetime import datetime
from pathlib import Path

from config import settings

# respaldo de la base de avistamientos y de la semilla, nunca de video, fotos, logs, modelo ni origen de la camara
# cada copia es una carpeta con fecha y hora en el nombre, con dexservatorio.db y semilla_especies.json
# primero se escribe en una carpeta .tmp, se verifica y recien ahi se renombra, una copia mala nunca reemplaza a una buena

START, ADMIN, PERIODIC = "inicio", "admin", "periodica"
KINDS = (START, ADMIN, PERIODIC)
BEFORE_RESTORE = "antes_de_restaurar"
DB_NAME = "dexservatorio.db"
SEED_NAME = "semilla_especies.json"
STAMP_FORMAT = "%Y%m%d-%H%M%S"
TMP_SUFFIX = ".tmp"

# un solo respaldo a la vez, un guardado del panel mientras corre el de inicio espera su turno
_lock = threading.Lock()


class BackupError(Exception):
    pass


def keep_for(kind):
    # copias que se conservan de cada rotacion, la periodica guarda mas porque se hace mas seguido
    return settings.BACKUP_PERIODIC_KEEP if kind == PERIODIC else settings.BACKUP_KEEP


def log(message):
    # queda en el log del supervisor, que recoge lo que escribe el servidor
    print(f"respaldo: {message}", file=sys.stderr, flush=True)


def copy_time(path):
    # fecha de una copia sacada de su nombre, none si el nombre no es de una copia
    try:
        return datetime.strptime(Path(path).name[:15], STAMP_FORMAT)
    except ValueError:
        return None


def list_copies(folder):
    # copias terminadas de una rotacion, de la mas antigua a la mas nueva, sin las .tmp
    folder = Path(folder)
    if not folder.is_dir():
        return []
    copies = [path for path in folder.iterdir()
              if path.is_dir() and not path.name.endswith(TMP_SUFFIX) and copy_time(path) is not None]
    return sorted(copies, key=lambda path: (copy_time(path), path.name))


def check_database(db, label):
    # integrity_check y la tabla especie con datos, una base vacia tambien pasa integrity_check
    try:
        conn = sqlite3.connect(Path(db).resolve().as_uri() + "?mode=ro", uri=True)
        try:
            result = [row[0] for row in conn.execute("PRAGMA integrity_check")]
            species = conn.execute("SELECT COUNT(*) FROM especie").fetchone()[0] if result == ["ok"] else 0
        finally:
            conn.close()
    except sqlite3.Error as error:
        raise BackupError(f"la base de {label} no se puede leer: {error}") from None
    if result != ["ok"]:
        raise BackupError(f"la base de {label} no pasa integrity_check: {'; '.join(map(str, result[:3]))}")
    if not species:
        raise BackupError(f"la base de {label} no tiene especies")


def check_copy(folder):
    # la base debe pasar la verificacion y la semilla debe ser una lista json con especies
    folder = Path(folder)
    db = folder / DB_NAME
    if not db.is_file():
        raise BackupError(f"falta {DB_NAME} en {folder}")
    check_database(db, folder.name)
    try:
        seed = json.loads((folder / SEED_NAME).read_text(encoding="utf-8"))
    except (OSError, ValueError) as error:
        raise BackupError(f"la semilla de {folder.name} no se puede leer: {error}") from None
    if not isinstance(seed, list) or not seed:
        raise BackupError(f"la semilla de {folder.name} no tiene especies")


def copy_database(source, target):
    # api de respaldo en linea de sqlite, segura con el programa encendido y la base en modo wal
    # mode=rw no crea la base si falta, sin esto se copiaba una base vacia
    src = sqlite3.connect(Path(source).resolve().as_uri() + "?mode=rw", uri=True,
                          timeout=settings.DB_BUSY_TIMEOUT_SECONDS)
    try:
        dst = sqlite3.connect(target)
        try:
            src.backup(dst)
            # la copia queda en un solo archivo, sin -wal ni -shm
            dst.execute("PRAGMA journal_mode = DELETE")
        finally:
            dst.close()
    finally:
        src.close()


def free_name(folder, now):
    # dos guardados en el mismo segundo no deben pisarse
    base = now.strftime(STAMP_FORMAT)
    name, number = base, 2
    while (folder / name).exists() or (folder / (name + TMP_SUFFIX)).exists():
        name, number = f"{base}-{number}", number + 1
    return name


def make_copy(db_path, seed_path, folder, now, check=check_copy):
    folder = Path(folder)
    folder.mkdir(parents=True, exist_ok=True)
    name = free_name(folder, now)
    temporary = folder / (name + TMP_SUFFIX)
    temporary.mkdir()
    try:
        copy_database(db_path, temporary / DB_NAME)
        shutil.copyfile(seed_path, temporary / SEED_NAME)
        check(temporary)
    except Exception:
        shutil.rmtree(temporary, ignore_errors=True)
        raise
    final = folder / name
    temporary.rename(final)
    return final


def prune(folder, keep):
    # se llama solo despues de una copia buena, asi nunca se borra una buena para dejar lugar a una mala
    removed = []
    for old in list_copies(folder)[:-keep]:
        shutil.rmtree(old, ignore_errors=True)
        removed.append(old.name)
    return removed


def recent_copy(folder, now, interval):
    # una copia de inicio mas nueva que el intervalo, una copia con fecha futura no cuenta
    copies = list_copies(folder)
    if not copies:
        return None
    last = copies[-1]
    age = (now - copy_time(last)).total_seconds()
    return last if 0 <= age < interval else None


def fingerprint(db, seed):
    # huella del contenido, las filas de las dos tablas y la semilla, sirve para no copiar si nada cambio
    hasher = hashlib.sha256()
    conn = sqlite3.connect(Path(db).resolve().as_uri() + "?mode=ro", uri=True,
                           timeout=settings.DB_BUSY_TIMEOUT_SECONDS)
    try:
        for table, key in (("especie", "id_especie"), ("avistamiento_log", "id_avistamiento")):
            for row in conn.execute(f"SELECT * FROM {table} ORDER BY {key}"):
                hasher.update(repr(tuple(row)).encode("utf-8"))
    finally:
        conn.close()
    hasher.update(Path(seed).read_bytes())
    return hasher.hexdigest()


def newest_copy(local_root):
    # la copia mas nueva de cualquier rotacion
    copies = [path for kind in KINDS for path in list_copies(Path(local_root) / kind)]
    return max(copies, key=lambda path: (copy_time(path), path.name), default=None)


def digest(path):
    return hashlib.sha256(Path(path).read_bytes()).hexdigest()


def send_copy(local, remote_folder):
    # copia una carpeta al destino de red, la compara por sha256 y recien ahi le pone su nombre final
    remote_folder = Path(remote_folder)
    final = remote_folder / local.name
    if final.is_dir():
        return False
    temporary = remote_folder / (local.name + TMP_SUFFIX)
    if temporary.exists():
        shutil.rmtree(temporary)
    temporary.mkdir(parents=True)
    for name in (DB_NAME, SEED_NAME):
        shutil.copyfile(local / name, temporary / name)
        if digest(local / name) != digest(temporary / name):
            shutil.rmtree(temporary, ignore_errors=True)
            raise BackupError(f"la copia de {local.name} en la red no coincide con la local")
    temporary.rename(final)
    return True


def with_timeout(function, timeout):
    # corre la funcion en un hilo aparte y no la espera mas que timeout
    # python no puede matar un hilo, si la red se cuelga el hilo queda solo hasta que windows corte la conexion
    outcome = {}

    def target():
        try:
            outcome["value"] = function()
        except BaseException as error:
            outcome["error"] = error

    thread = threading.Thread(target=target, daemon=True, name="respaldo-red")
    thread.start()
    thread.join(timeout)
    if thread.is_alive():
        raise TimeoutError(f"la red no respondio en {timeout:g} s")
    if "error" in outcome:
        raise outcome["error"]
    return outcome.get("value")


def sync_network(local_root, remote_root, timeout, deadline=None):
    # envia las copias locales que faltan en la red, las ultimas de cada rotacion, y poda la red
    # cada paso es un intento con su tiempo maximo, al primer fallo se deja para el siguiente respaldo
    # con deadline, por ejemplo al cerrar, cada intento usa solo el tiempo que queda
    def limit():
        if deadline is None:
            return timeout
        left = deadline - time.monotonic()
        if left <= 0:
            raise TimeoutError("no alcanzo el tiempo del cierre")
        return min(timeout, left)

    sent = []
    for kind in KINDS:
        remote_folder = Path(remote_root) / kind
        keep = keep_for(kind)
        for local in list_copies(Path(local_root) / kind)[-keep:]:
            if with_timeout(lambda: send_copy(local, remote_folder), limit()):
                sent.append(f"{kind}/{local.name}")
        with_timeout(lambda: prune(remote_folder, keep), limit())
    return sent


def run_backup(kind, db_path=None, seed_path=None, local_root=None, remote_root=None, now=None, local_done=None,
               keep=None, interval=None, timeout=None, check=check_copy, deadline=None):
    # nunca lanza errores, todo lo que falla queda en el log y el programa sigue igual
    db_path = Path(db_path or settings.DB_PATH)
    seed_path = Path(seed_path or settings.SEED_PATH)
    local_root = Path(local_root or settings.BACKUP_DIR)
    keep = keep or keep_for(kind)
    interval = settings.BACKUP_START_INTERVAL_SECONDS if interval is None else interval
    timeout = timeout or settings.BACKUP_NETWORK_TIMEOUT_SECONDS
    result = {"local": None, "red": None}
    # con deadline no se espera a otro respaldo mas alla del tope, por ejemplo al cerrar
    wait = -1 if deadline is None else max(0, deadline - time.monotonic())
    if not _lock.acquire(timeout=wait):
        result["local"] = "ocupado"
        log(f"copia {kind} no hecha, hay otro respaldo en curso")
        if local_done is not None:
            local_done.set()
        return result
    try:
        try:
            now = now or datetime.now()
            folder = local_root / kind
            recent = recent_copy(folder, now, interval) if kind == START else None
            last = newest_copy(local_root) if kind == PERIODIC else None
            if recent is not None:
                result["local"] = "reciente"
                log(f"copia de inicio no necesaria, la ultima es {recent.name}")
            elif last is not None and fingerprint(db_path, seed_path) == fingerprint(last / DB_NAME, last / SEED_NAME):
                result["local"] = "sin cambios"
                log(f"copia {kind} no necesaria, la base no cambio desde {last.parent.name}/{last.name}")
            else:
                copy = make_copy(db_path, seed_path, folder, now, check)
                removed = prune(folder, keep)
                result["local"] = copy.name
                log(f"copia local {kind}/{copy.name} verificada" + (f", se quitan {', '.join(removed)}" if removed else ""))
        except Exception as error:
            result["local"] = "error"
            log(f"no se pudo hacer la copia local de {kind}: {error}")
        finally:
            if local_done is not None:
                local_done.set()
        if remote_root:
            try:
                sent = sync_network(local_root, remote_root, timeout, deadline)
                result["red"] = sent
                if sent:
                    log(f"enviadas a la red: {', '.join(sent)}")
            except Exception as error:
                result["red"] = "error"
                log(f"no se pudo enviar a la red {remote_root}, la copia local queda y se reenvia en el proximo respaldo: "
                    f"{error}")
    finally:
        _lock.release()
    return result


def start_backup(kind, remote_root=None, **options):
    # respaldo en segundo plano, devuelve un evento que se marca cuando termina la parte local
    local_done = threading.Event()
    if remote_root is None:
        remote_root = settings.resolve_backup_network()
    thread = threading.Thread(target=run_backup, args=(kind,), daemon=True, name=f"respaldo-{kind}",
                              kwargs={**options, "remote_root": remote_root, "local_done": local_done})
    thread.start()
    return local_done


class PeriodicBackup:
    # copia cada cierto tiempo mientras el programa corre y una ultima al cerrarlo de forma ordenada
    def __init__(self, interval=None, shutdown_limit=None, remote_root=None, **options):
        self.interval = interval or settings.resolve_backup_period()
        self.shutdown_limit = settings.BACKUP_SHUTDOWN_LIMIT_SECONDS if shutdown_limit is None else shutdown_limit
        self.remote_root = remote_root
        self.options = options
        self._stop = threading.Event()
        self._thread = None

    def _remote(self):
        return settings.resolve_backup_network() if self.remote_root is None else self.remote_root

    def _loop(self):
        while not self._stop.wait(self.interval):
            run_backup(PERIODIC, remote_root=self._remote(), **self.options)

    def start(self):
        self._thread = threading.Thread(target=self._loop, daemon=True, name="respaldo-periodico")
        self._thread.start()

    def stop(self):
        # copia al cerrar con tope, lo que no alcance a llegar a la red se reenvia en el siguiente inicio
        self._stop.set()
        started = time.monotonic()
        deadline = started + self.shutdown_limit
        final = threading.Thread(target=run_backup, args=(PERIODIC,), daemon=True, name="respaldo-cierre",
                                 kwargs={**self.options, "remote_root": self._remote(), "deadline": deadline})
        final.start()
        final.join(self.shutdown_limit)
        if final.is_alive():
            log(f"la copia al cerrar no termino en {self.shutdown_limit:g} s, el programa se cierra igual")
        log(f"el cierre espero {time.monotonic() - started:.2f} s por la copia")
