import argparse
import hashlib
import shutil
from pathlib import Path

from config import settings

CHUNK_SIZE = 1024 * 1024


def sha256_of(path):
    digest = hashlib.sha256()
    with open(path, "rb") as file:
        for chunk in iter(lambda: file.read(CHUNK_SIZE), b""):
            digest.update(chunk)
    return digest.hexdigest().upper()


def copy_model(source, destination):
    source, destination = Path(source), Path(destination)
    if not source.is_file():
        raise FileNotFoundError(f"No existe el archivo de origen: {source.name}")
    # nunca se pisa un archivo que ya existe
    if destination.exists():
        raise FileExistsError(f"El destino ya existe: {destination.name}")

    destination.parent.mkdir(parents=True, exist_ok=True)
    shutil.copyfile(source, destination)

    digest = sha256_of(source)
    if sha256_of(destination) != digest:
        # solo se borra la copia que acaba de crear este script, el origen no se toca
        destination.unlink()
        raise ValueError("La copia no es idéntica al original y se eliminó")
    return digest


def main():
    parser = argparse.ArgumentParser(description="Copia el modelo y verifica el SHA256")
    parser.add_argument("source", help="ruta del modelo original")
    parser.add_argument("destination", nargs="?", default=settings.MODEL_PATH)
    args = parser.parse_args()

    digest = copy_model(args.source, args.destination)
    print(f"Copia verificada. SHA256 de origen y destino: {digest}")


if __name__ == "__main__":
    main()
