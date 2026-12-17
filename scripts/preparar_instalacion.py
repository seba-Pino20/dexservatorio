import argparse
import os
import re
import shutil
import ssl
import subprocess
import sys
import urllib.error
import urllib.request
from pathlib import Path
from urllib.parse import urlsplit

# prepara la instalacion de instalar_requisitos.bat antes de crear o descargar nada, los .sh de linux usan --revisar-entorno
# decide entre pytorch para cpu o para gpu, revisa internet y el .venv que ya exista, y deja las listas de paquetes
# solo usa la biblioteca estandar, corre con el python del sistema que se usara para crear el .venv

ROOT_DIR = Path(__file__).resolve().parent.parent
REQUIREMENTS = ROOT_DIR / "requirements.txt"
# en windows el .venv tiene Scripts\python.exe y en linux bin/python
VENV_PYTHON = ROOT_DIR / ".venv" / ("Scripts/python.exe" if os.name == "nt" else "bin/python")
PYPI_URL = "https://pypi.org/simple/"
CPU_INDEX = "https://download.pytorch.org/whl/cpu"
TORCH_NAMES = ("torch==", "torchvision==")
# tamanos medidos en download.pytorch.org para torch 2.14.1 y python 3.12, mas el resto de los paquetes
DOWNLOAD_SIZE = {"cpu": "unos 300 MB", "gpu": "unos 2,8 GB"}


class InstallError(Exception):
    pass


def read_requirements(path=REQUIREMENTS):
    # devuelve el indice de pytorch con cuda, los paquetes comunes y las lineas de torch tal como estan fijadas
    gpu_index, common, torch = None, [], []
    for raw in path.read_text(encoding="utf-8").splitlines():
        line = raw.strip()
        if not line or line.startswith("#"):
            continue
        if line.lower().startswith("--extra-index-url"):
            gpu_index = line.split(None, 1)[1].strip()
        elif line.lower().startswith(("--index-url", "-r ")):
            continue
        elif line.lower().startswith(TORCH_NAMES):
            torch.append(line)
        else:
            common.append(line)
    if not gpu_index or len(torch) != 2:
        raise InstallError("requirements.txt no tiene el indice de PyTorch o las lineas de torch y torchvision")
    return gpu_index, common, torch


def cuda_needed(torch_lines):
    # la etiqueta +cu126 de requirements.txt dice que cuda necesita la rueda, 126 es 12.6
    match = re.search(r"\+cu(\d+)(\d)\b", torch_lines[0])
    if not match:
        raise InstallError("La linea de torch en requirements.txt no tiene la etiqueta de CUDA, por ejemplo +cu126")
    return int(match.group(1)), int(match.group(2))


def cpu_lines(torch_lines):
    # con la etiqueta +cpu, sin ella pip da por cumplido un torch+cu126 ya instalado y /cpu no lo cambiaba
    return [line.split("+")[0] + "+cpu" for line in torch_lines]


def read_driver(which=shutil.which, run=subprocess.run):
    # lee la version de cuda que admite el controlador, la que muestra nvidia-smi arriba a la derecha
    # los controladores nuevos la llaman CUDA UMD Version y los anteriores CUDA Version
    # devuelve (version o none, nombre de la gpu o vacio, motivo si no se pudo)
    path = which("nvidia-smi")
    if not path:
        return None, "", "No se encontro una GPU NVIDIA (falta nvidia-smi)"
    try:
        result = run([path], capture_output=True, text=True, timeout=30)
    except (OSError, subprocess.SubprocessError):
        result = None
    match = re.search(r"CUDA (?:UMD )?Version:\s*(\d+)\.(\d+)", result.stdout) if result and result.returncode == 0 else None
    if not match:
        return None, "", "El controlador NVIDIA no respondio bien a nvidia-smi, puede estar mal instalado"
    name = ""
    try:
        named = run([path, "--query-gpu=name", "--format=csv,noheader"], capture_output=True, text=True, timeout=30)
        if named.returncode == 0 and named.stdout.strip():
            name = named.stdout.strip().splitlines()[0].strip()
    except (OSError, subprocess.SubprocessError):
        pass
    return (int(match.group(1)), int(match.group(2))), name, ""


def version_text(version):
    return "%d.%d" % version


def choose_mode(forced, needed, driver, name, reason):
    # devuelve el modo y la linea que lo explica, con /gpu sin una gpu que sirva se detiene con el motivo
    if forced == "cpu":
        return "cpu", "Se instala PyTorch para CPU, como se pidio."
    if driver is None:
        problem = reason
        action = "Para usar la GPU reinstale el controlador NVIDIA y ejecute de nuevo." if "no respondio" in reason else ""
    elif driver < needed:
        problem = "El controlador NVIDIA admite CUDA %s y la GPU necesita %s o mas" % (version_text(driver), version_text(needed))
        action = "Para usar la GPU actualice el controlador NVIDIA y ejecute de nuevo."
    else:
        return "gpu", "GPU %s con CUDA %s: se instala PyTorch para GPU (CUDA %s)." % (
            name or "NVIDIA", version_text(driver), version_text(needed))
    if forced == "gpu":
        raise InstallError("Se pidio /gpu pero %s. Ejecute sin /gpu para instalar la version CPU." % (problem[0].lower() + problem[1:]))
    return "cpu", ("%s: se instala PyTorch para CPU. %s" % (problem, action)).strip()


def site_root(url):
    # solo la raiz del sitio, una descarga directa redirigida pasaria a pedirse completa
    parts = urlsplit(url)
    return "%s://%s/" % (parts.scheme, parts.netloc)


def reachable(error):
    # el sitio contesto aunque sea con un error, hay conexion, pip usa sus propios certificados
    if isinstance(error, urllib.error.HTTPError):
        return True
    return isinstance(getattr(error, "reason", None), ssl.SSLCertVerificationError)


def has_internet(urls, opener=urllib.request.urlopen):
    # solo pide la cabecera, no descarga nada, respeta HTTPS_PROXY igual que pip
    for url in urls:
        try:
            opener(urllib.request.Request(url, method="HEAD"), timeout=10).close()
        except (OSError, ValueError) as error:
            if not reachable(error):
                return False
    return True


def venv_problem(python=VENV_PYTHON, run=subprocess.run):
    # un .venv copiado de otro pc o creado con otro python no arranca, se avisa en vez de instalar encima
    if not python.is_file():
        return None
    try:
        result = run([str(python), "-m", "scripts.revisar_python"], cwd=ROOT_DIR, capture_output=True, text=True,
                     timeout=60)
    except (OSError, subprocess.SubprocessError):
        result = None
    if result is not None and result.returncode == 0:
        return None
    return ("El .venv que ya existe no funciona en este PC (es de otro PC o de otro Python). "
            "Cambiele el nombre o borrelo y ejecute de nuevo.")


def check_environment(urls, venv_check=venv_problem, internet=has_internet, out=print):
    # para los instaladores de linux, el .venv que exista y la conexion, antes de crear o descargar nada
    problem = venv_check()
    # una rueda local, por ejemplo desde un pendrive, no necesita internet
    sites = [site_root(url) for url in urls if url.startswith(("http://", "https://"))]
    if not problem and not internet([PYPI_URL] + sites):
        problem = "Sin conexion a internet: la instalacion lo necesita una sola vez. Conecte el equipo y ejecute de nuevo."
    if problem:
        out(problem)
        return 1
    return 0


def check_gpu():
    # se corre con el python del .venv despues de instalar, prueba una operacion real en la gpu
    try:
        import torch

        ok = torch.cuda.is_available() and torch.ones(1, device="cuda").add(1).item() == 2
    except Exception:
        ok = False
    if not ok:
        print("PyTorch se instalo pero no pudo usar la GPU. Ejecute instalar_requisitos.bat /cpu para la version CPU.")
        return 1
    print("PyTorch usa la GPU: %s" % torch.cuda.get_device_name(0))
    return 0


def prepare(out_dir, forced=None, dry_run=False, requirements=REQUIREMENTS, driver_reader=read_driver,
            internet=has_internet, venv_check=venv_problem, out=print):
    gpu_index, common, torch = read_requirements(requirements)
    needed = cuda_needed(torch)
    # con cpu pedida no hace falta mirar la gpu
    driver, name, reason = (None, "", "") if forced == "cpu" else driver_reader()
    mode, explanation = choose_mode(forced, needed, driver, name, reason)
    index = gpu_index if mode == "gpu" else CPU_INDEX
    torch = torch if mode == "gpu" else cpu_lines(torch)
    out(explanation)

    online = internet([PYPI_URL, index + "/"])
    if dry_run:
        out("Modo prueba: no se crea ni se instala nada.")
        out("Internet: %s" % ("si" if online else "NO, la instalacion real se detendria"))
        out("Paquetes comunes que se instalarian:")
        for line in common:
            out(line)
        out("PyTorch para %s, desde %s:" % (mode.upper(), index.split("//", 1)[-1]))
        for line in torch:
            out(line)
        return mode
    # primero lo local, un .venv roto no se arregla con internet
    problem = venv_check()
    if problem:
        raise InstallError(problem)
    if not online:
        raise InstallError("Sin conexion a internet: la instalacion lo necesita una sola vez (%s). "
                           "Conecte el PC y ejecute de nuevo." % DOWNLOAD_SIZE[mode])

    out_dir = Path(out_dir)
    out_dir.mkdir(parents=True, exist_ok=True)
    (out_dir / "principal.txt").write_text("\n".join(common) + "\n", encoding="utf-8")
    (out_dir / "torch.txt").write_text("\n".join(torch) + "\n", encoding="utf-8")
    # el .bat llama a plan.cmd y el instalador de linux lee plan.sh, para recibir el modo y el indice
    # se escriben los bytes tal cual, write_text en windows cambiaria cada salto de linea
    values = (mode, index, DOWNLOAD_SIZE[mode])
    (out_dir / "plan.cmd").write_bytes(('@set "DEX_MODO=%s"\r\n@set "DEX_INDICE=%s"\r\n@set "DEX_TAMANO=%s"\r\n'
                                        % values).encode("ascii"))
    (out_dir / "plan.sh").write_bytes(("DEX_MODO='%s'\nDEX_INDICE='%s'\nDEX_TAMANO='%s'\n" % values).encode("ascii"))
    return mode


def main(argv=None):
    parser = argparse.ArgumentParser(description="Prepara la instalacion de instalar_requisitos.bat")
    parser.add_argument("carpeta", nargs="?", help="carpeta temporal donde quedan las listas y el plan")
    parser.add_argument("--forzar", choices=("cpu", "gpu"))
    parser.add_argument("--probar", action="store_true")
    parser.add_argument("--revisar-gpu", action="store_true")
    parser.add_argument("--revisar-entorno", action="store_true", help="solo revisa el .venv y la conexion, para linux")
    parser.add_argument("--url", action="append", default=[], help="otro sitio del que se descargara, con --revisar-entorno")
    args = parser.parse_args(argv)
    if args.revisar_gpu:
        return check_gpu()
    if args.revisar_entorno:
        return check_environment(args.url)
    if not args.carpeta and not args.probar:
        parser.error("falta la carpeta temporal")
    try:
        prepare(args.carpeta, forced=args.forzar, dry_run=args.probar)
    except InstallError as error:
        print(error)
        return 1
    return 0


if __name__ == "__main__":
    sys.exit(main())
