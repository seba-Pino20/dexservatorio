import argparse
import os
import shutil
import sqlite3
import sys
from datetime import datetime
from pathlib import Path

from backend import respaldo
from config import settings

# deja una copia del respaldo como base activa, con el programa detenido
# por defecto toma la copia mas reciente que pase la verificacion, del equipo o de la red
# antes guarda la base y la semilla que habia en respaldos\antes_de_restaurar, esa carpeta no se borra sola
# uso: .venv\Scripts\python.exe -m scripts.restaurar_respaldo [--lista] [--origen local|red] [--copia CARPETA]

LOCAL, NETWORK = "local", "red"
CONFIRM_WORD = "SI"
WORK_NAME = "restauracion.tmp"


def program_running():
    # el puerto o un supervisor vivo, entre dos reinicios del servidor el puerto queda libre un momento
    from backend.instancia import running_supervisor
    from scripts.revisar_arranque import port_open

    return port_open(settings.HOST, settings.PORT) or running_supervisor() is not None


def find_copies(local_root, remote_root, timeout, out=print):
    # lista de (origen, rotacion, carpeta), de la mas antigua a la mas nueva, con la local primero si empatan
    found = [(LOCAL, kind, path) for kind in respaldo.KINDS for path in respaldo.list_copies(local_root / kind)]
    if remote_root:
        try:
            found += respaldo.with_timeout(
                lambda: [(NETWORK, kind, path) for kind in respaldo.KINDS
                         for path in respaldo.list_copies(Path(remote_root) / kind)], timeout)
        except Exception as error:
            out(f"Aviso: no se pudo leer la red {remote_root}: {error}")
    return sorted(found, key=lambda item: (respaldo.copy_time(item[2]), item[0] == LOCAL))


def summary(db):
    conn = sqlite3.connect(Path(db).resolve().as_uri() + "?mode=ro", uri=True)
    try:
        total, last = conn.execute("SELECT COUNT(*), MAX(fecha_hora) FROM avistamiento_log").fetchone()
        species = conn.execute("SELECT COUNT(*) FROM especie").fetchone()[0]
    finally:
        conn.close()
    return f"{species} especies, {total} avistamientos, el ultimo {last or 'ninguno'}"


def fetch(copy, work):
    # se trae a una carpeta de trabajo local y se verifica ahi, sqlite no se abre sobre la red
    if work.exists():
        shutil.rmtree(work)
    work.mkdir(parents=True)
    for name in (respaldo.DB_NAME, respaldo.SEED_NAME):
        shutil.copyfile(copy / name, work / name)
    respaldo.check_copy(work)
    return work


def save_current(db_path, seed_path, folder):
    # la base con su -wal y -shm, asi no se pierde nada que estuviera sin pasar a la base
    folder.mkdir(parents=True)
    saved = []
    for path in (db_path, Path(f"{db_path}-wal"), Path(f"{db_path}-shm"), seed_path):
        if path.is_file():
            shutil.copy2(path, folder / path.name)
            saved.append(path.name)
    return saved


def put_in_place(copy, db_path, seed_path):
    # se escribe al lado con otro nombre y se reemplaza de una vez, nunca queda una base a medias
    db_path.parent.mkdir(parents=True, exist_ok=True)
    temporary = db_path.with_name(db_path.name + ".restaurando")
    if temporary.exists():
        temporary.unlink()
    respaldo.copy_database(copy / respaldo.DB_NAME, temporary)
    # el -wal viejo es de la base anterior, si queda sqlite lo aplicaria sobre la restaurada
    for suffix in ("-wal", "-shm"):
        old = Path(f"{db_path}{suffix}")
        if old.exists():
            old.unlink()
    os.replace(temporary, db_path)
    seed_temporary = seed_path.with_name(seed_path.name + ".restaurando")
    shutil.copyfile(copy / respaldo.SEED_NAME, seed_temporary)
    os.replace(seed_temporary, seed_path)


def main(argv=None, read=input, running=program_running, out=print, now=None):
    parser = argparse.ArgumentParser(description="Restaura la base y la semilla desde un respaldo, con el programa detenido")
    parser.add_argument("--lista", action="store_true", help="solo muestra las copias encontradas")
    parser.add_argument("--origen", choices=(LOCAL, NETWORK), help="usa solo las copias del equipo o solo las de la red")
    parser.add_argument("--copia", help="carpeta de una copia en particular, con dexservatorio.db y semilla_especies.json")
    parser.add_argument("--red", help=f"ruta de red de las copias, por defecto la de {settings.BACKUP_NETWORK_ENV}")
    parser.add_argument("--si", action="store_true", help="no pide confirmacion")
    args = parser.parse_args(argv)

    local_root = Path(settings.BACKUP_DIR)
    remote_root = Path(args.red) if args.red else settings.resolve_backup_network()
    timeout = settings.BACKUP_NETWORK_TIMEOUT_SECONDS

    if args.copia:
        found = [("indicada", "", Path(args.copia))]
    else:
        found = find_copies(local_root, remote_root if args.origen != LOCAL else None, timeout, out)
        if args.origen:
            found = [item for item in found if item[0] == args.origen]
    if args.lista:
        for origin, kind, path in found:
            out(f"{origin:6} {kind:7} {path.name:20} {path}")
        out(f"{len(found)} copias" if found else "No hay copias.")
        return 0

    if running():
        out("El programa esta corriendo. Cierrelo con detener_demo.bat, o quite la tarea programada, y ejecute de nuevo.")
        return 1
    if not found:
        out("No hay copias para restaurar.")
        return 1

    # la mas nueva que pase la verificacion, una copia danada se salta y se avisa
    work = local_root / WORK_NAME
    chosen = None
    for origin, kind, path in reversed(found):
        try:
            fetch(path, work)
        except (OSError, respaldo.BackupError) as error:
            out(f"Se salta {origin} {kind} {path.name}: {error}")
            continue
        chosen = (origin, kind, path)
        break
    if chosen is None:
        shutil.rmtree(work, ignore_errors=True)
        out("Ninguna copia paso la verificacion, no se cambio nada.")
        return 1

    origin, kind, path = chosen
    db_path, seed_path = Path(settings.DB_PATH), Path(settings.SEED_PATH)
    try:
        out(f"Copia elegida: {origin} {kind} {path.name} ({path})")
        out(f"  {summary(work / respaldo.DB_NAME)}")
        if db_path.is_file():
            out(f"Base actual: {summary(db_path)}")
        if not args.si:
            answer = read(f"Escriba {CONFIRM_WORD} para dejar esta copia como base activa, o Enter para cancelar: ")
            if answer.strip().upper() != CONFIRM_WORD:
                out("No se cambio nada.")
                return 1
        before = respaldo.free_name(local_root / respaldo.BEFORE_RESTORE, now or datetime.now())
        saved = save_current(db_path, seed_path, local_root / respaldo.BEFORE_RESTORE / before)
        if saved:
            out(f"Lo que habia quedo en {local_root / respaldo.BEFORE_RESTORE / before}: {', '.join(saved)}")
        put_in_place(work, db_path, seed_path)
        respaldo.check_database(db_path, db_path.name)
        out(f"Restaurada. Base activa: {summary(db_path)}")
    finally:
        shutil.rmtree(work, ignore_errors=True)
    return 0


if __name__ == "__main__":
    sys.exit(main())
