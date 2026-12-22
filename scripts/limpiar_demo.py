import argparse
import getpass
import os
import shutil
import stat
import subprocess
import sys
from dataclasses import dataclass
from pathlib import Path

from config import settings

# lista lo que el programa deja fuera de su carpeta en windows y, con confirmacion, lo borra de forma definitiva
# no toca la carpeta del programa (.venv, base, modelo), la instalacion de python ni otros proyectos
# lo compartido con otros programas solo se avisa, y la cache de pip es opcional con no por defecto
# uso: limpiar_demo.bat [/probar], la lista completa esta en docs/instalacion.md

DELETE, OPTIONAL, NOTICE = "borrar", "opcional", "aviso"
# los respaldos de la base se conservan, sirven para restaurar en este equipo o en uno de reemplazo
KEEP_IN_DATA_DIR = ("respaldos",)
CONFIRM_WORD = "SI"
TASK_NAMES = ("Dexservatorio Servidor", "Dexservatorio Navegador")


@dataclass
class Item:
    action: str
    title: str
    path: Path = None
    detail: str = ""
    keep: tuple = ()


def folder_size(path):
    total = 0
    for root, dirs, files in os.walk(path):
        for name in files:
            try:
                total += os.lstat(os.path.join(root, name)).st_size
            except OSError:
                pass
    return total


def megabytes(size):
    return "%.1f MB" % (size / 2**20)


def is_link(path):
    # en windows un junction no cuenta como enlace para os.path.islink, por eso se mira el atributo
    try:
        info = os.lstat(path)
    except OSError:
        return False
    return stat.S_ISLNK(info.st_mode) or bool(getattr(info, "st_file_attributes", 0) & stat.FILE_ATTRIBUTE_REPARSE_POINT)


def has_links_inside(path):
    for root, dirs, files in os.walk(path):
        for name in dirs + files:
            if is_link(os.path.join(root, name)):
                return True
    return False


def unsafe_data_dir(path, environ):
    # devuelve el motivo si la carpeta de datos no se debe borrar, por ejemplo con DEXSERVATORIO_DATOS mal puesta
    path = Path(os.path.abspath(path))
    program = Path(os.path.abspath(settings.BASE_DIR))
    protected = [Path(os.path.abspath(environ[name])) for name in ("USERPROFILE", "LOCALAPPDATA", "APPDATA", "TEMP")
                 if environ.get(name)]
    if path == Path(path.anchor) or any(path == folder or path in folder.parents for folder in protected):
        return "es una carpeta del sistema o de su usuario"
    if path == program or program in path.parents or path in program.parents:
        return "contiene la carpeta del programa o esta dentro de ella"
    if environ.get(settings.DATA_DIR_ENV, "").strip():
        if not ((path / "logs").is_dir() or (path / "origen.bin").is_file()):
            return "no parece la carpeta de datos del programa (no tiene logs ni origen.bin)"
    return ""


def data_dir_item(environ):
    path = settings.resolve_user_data_dir(environ=environ, system="win32")
    if not path.is_dir():
        return None
    problem = unsafe_data_dir(path, environ)
    if problem:
        return Item(NOTICE, "Carpeta de datos (no se borra: %s)" % problem, path)
    names = sorted(entry.name for entry in path.iterdir())
    detail = "contiene: " + ", ".join(names) if names else "vacia"
    if "origen.bin" in names or "origen.txt" in names:
        detail += ". Se pierde el origen de la camara guardado"
    if "respaldos" in names:
        detail += ". Se conservan los respaldos de la base que hay en respaldos, para restaurar despues"
    return Item(DELETE, "Carpeta de datos (logs, origen guardado y perfil del navegador, sin los respaldos)", path, detail,
                keep=KEEP_IN_DATA_DIR)


def temp_items(environ, user):
    temp = Path(environ.get("TEMP", "")) if environ.get("TEMP") else None
    if temp is None or not temp.is_dir():
        return []
    items = [Item(DELETE, "Carpeta temporal del instalador", path) for path in sorted(temp.glob("dexservatorio_instalacion_*"))
             if path.is_dir()]
    inductor = temp / ("torchinductor_" + user)
    if inductor.is_dir():
        items.append(Item(DELETE, "Cache de PyTorch en la carpeta temporal", inductor))
    return items


def pip_cache_dir(python=sys.executable, run=subprocess.run):
    try:
        result = run([python, "-m", "pip", "cache", "dir"], capture_output=True, text=True, timeout=60)
    except (OSError, subprocess.SubprocessError):
        return None
    text = result.stdout.strip()
    return Path(text) if result.returncode == 0 and text else None


def powershell_lines(command, run=subprocess.run):
    try:
        result = run(["powershell.exe", "-NoProfile", "-Command", command], capture_output=True, text=True, timeout=120)
    except (OSError, subprocess.SubprocessError):
        return []
    return [line.strip() for line in result.stdout.splitlines() if line.strip()]


def python_programs():
    # el python del .venv y el python base que este usa, que es el que ve el firewall
    folders = {Path(sys.executable).parent, Path(getattr(sys, "_base_executable", sys.executable)).parent,
               settings.BASE_DIR / ".venv" / "Scripts"}
    return sorted({str(folder / name) for folder in folders for name in ("python.exe", "pythonw.exe")})


def firewall_rules(programs, lines=powershell_lines):
    # se filtra por programa, recorrer todas las reglas una por una tarda minutos
    quoted = ",".join("'%s'" % program.replace("'", "''") for program in programs)
    command = ("foreach ($p in @(%s)) { Get-NetFirewallApplicationFilter -Program $p -ErrorAction SilentlyContinue | "
               "Get-NetFirewallRule | ForEach-Object { $_.DisplayName + ' | ' + $_.Direction + ' | ' + $p } }" % quoted)
    return lines(command)


def scheduled_tasks(lines=powershell_lines):
    names = ",".join("'%s'" % name for name in TASK_NAMES)
    return lines("Get-ScheduledTask -TaskName %s -ErrorAction SilentlyContinue | ForEach-Object { $_.TaskName }" % names)


def collect(environ=os.environ, user=None, pip_dir=None, rules=None, tasks=None):
    items = []
    data = data_dir_item(environ)
    if data:
        items.append(data)
    items += temp_items(environ, user or getpass.getuser())
    if pip_dir and Path(pip_dir).is_dir():
        items.append(Item(OPTIONAL, "Cache de pip (compartida con todos los proyectos de Python de este usuario)",
                          Path(pip_dir), "se vacia con pip cache purge, solo si lo confirma aparte"))
    cuda = Path(environ["APPDATA"]) / "NVIDIA" / "ComputeCache" if environ.get("APPDATA") else None
    if cuda and cuda.is_dir():
        items.append(Item(NOTICE, "Cache de CUDA del controlador NVIDIA (la usan todos los programas con GPU)", cuda))
    for rule in rules or []:
        items.append(Item(NOTICE, "Regla del firewall: " + rule,
                          detail="para quitarla abra wf.msc como administrador, Reglas de entrada, y eliminela. "
                                 "Si es del Python del sistema puede servir a otros proyectos"))
    for task in tasks or []:
        items.append(Item(NOTICE, "Tarea programada: " + task,
                          detail="se quita con scripts\\quitar_tarea.ps1 del repositorio, como administrador"))
    items.append(Item(NOTICE, "Historial y cache de http://127.0.0.1:8000 en su navegador",
                      detail="se borran desde el propio navegador"))
    return items


def show(items, out=print):
    labels = {DELETE: "[se borra] ", OPTIONAL: "[opcional] ", NOTICE: "[solo aviso]"}
    for item in items:
        size = (" (%s)" % megabytes(folder_size(item.path))) if item.path and item.action != NOTICE else ""
        out("%s %s%s" % (labels[item.action], item.title, size))
        if item.path:
            out("             %s" % item.path)
        if item.detail:
            out("             %s" % item.detail)


def remove_tree(path):
    def retry_writable(function, failed, info):
        # un archivo de solo lectura se vuelve escribible y se intenta de nuevo
        os.chmod(failed, stat.S_IWRITE)
        function(failed)

    if sys.version_info >= (3, 12):
        shutil.rmtree(path, onexc=retry_writable)
    else:
        shutil.rmtree(path, onerror=retry_writable)


def delete(items, out=print):
    freed = 0
    for item in items:
        if item.action != DELETE:
            continue
        if is_link(item.path) or has_links_inside(item.path):
            out("No se borra %s: tiene enlaces o junctions, revisela a mano." % item.path)
            continue
        # con algo que conservar se borra lo de adentro menos eso, si no la carpeta entera
        targets = [child for child in item.path.iterdir() if child.name not in item.keep] if item.keep else [item.path]
        size = sum(folder_size(target) if target.is_dir() else os.lstat(target).st_size for target in targets)
        try:
            for target in targets:
                if target.is_dir():
                    remove_tree(target)
                else:
                    target.unlink()
        except OSError as error:
            out("No se pudo borrar %s: %s. Cierre los programas que la usen y ejecute de nuevo." % (item.path, error))
            continue
        freed += size
        out("Borrada: %s" % item.path + (" (se conservan: %s)" % ", ".join(item.keep) if item.keep else ""))
    return freed


def demo_running(is_open=None, supervisor=None):
    # el puerto o un supervisor vivo, entre dos reinicios del servidor el puerto queda libre un momento
    if is_open is None:
        from scripts.revisar_arranque import port_open as is_open
    if supervisor is None:
        from backend.instancia import running_supervisor as supervisor
    return is_open(settings.HOST, settings.PORT) or supervisor() is not None


def ask(prompt, read=input):
    try:
        return read(prompt).strip().upper() == CONFIRM_WORD
    except EOFError:
        return False


def run(dry_run=False, items=None, running=demo_running, read=input, purge=None, out=print):
    if running():
        out("La demostracion esta corriendo. Cierrela primero con detener_demo.bat y ejecute de nuevo.")
        return 1
    if items is None:
        items = collect(pip_dir=pip_cache_dir(), rules=firewall_rules(python_programs()), tasks=scheduled_tasks())
    out("Esto es lo que el programa dejo fuera de su carpeta:")
    show(items, out)
    to_delete = [item for item in items if item.action == DELETE]
    optional = [item for item in items if item.action == OPTIONAL]
    if dry_run:
        out("Modo prueba: no se borra nada.")
        return 0
    if not to_delete and not optional:
        out("No hay nada que borrar.")
        return 0
    freed = 0
    if to_delete:
        out("El borrado es definitivo, no pasa por la papelera.")
        if ask("Escriba %s para borrar lo marcado [se borra], o Enter para cancelar: " % CONFIRM_WORD, read):
            freed = delete(to_delete, out)
        else:
            out("No se borro nada de la lista.")
    for item in optional:
        if ask("Vaciar tambien la cache de pip de todo este usuario? Escriba %s para vaciarla, Enter para dejarla: "
               % CONFIRM_WORD, read):
            before = folder_size(item.path)
            if (purge or purge_pip)():
                freed += before - (folder_size(item.path) if item.path.is_dir() else 0)
                out("Cache de pip vaciada.")
            else:
                out("No se pudo vaciar la cache de pip. Revise el mensaje de pip de arriba.")
    out("Espacio liberado: %s" % megabytes(freed))
    return 0


def purge_pip(python=sys.executable):
    return subprocess.run([python, "-m", "pip", "cache", "purge"]).returncode == 0


def main(argv=None):
    parser = argparse.ArgumentParser(description="Limpia lo que la demostracion deja fuera de su carpeta")
    parser.add_argument("--probar", action="store_true", help="solo muestra la lista, no borra nada")
    args = parser.parse_args(argv)
    if sys.platform != "win32":
        print("Este limpiador es para Windows.")
        return 1
    return run(dry_run=args.probar)


if __name__ == "__main__":
    sys.exit(main())
