import argparse
import getpass
import sys

from backend.captura.origen import source_type
from backend.origen_cifrado import SourceError, load_source, save_source, uses_dpapi

TYPE_NAMES = {"file": "archivo de video", "http": "flujo MJPEG por HTTP", "rtsp": "flujo RTSP"}


def main(argv=None, ask=getpass.getpass):
    parser = argparse.ArgumentParser(
        description="Guarda el origen del video para este usuario, cifrado con DPAPI en Windows y en un archivo "
                    "privado (permisos 600) en Linux")
    parser.add_argument("--estado", action="store_true", help="muestra solo el tipo de origen guardado")
    args = parser.parse_args(argv)

    try:
        if args.estado:
            source = load_source()
            print("Origen guardado:", TYPE_NAMES[source_type(source)] if source else "ninguno")
            return 0
        # no se muestra lo que se escribe, porque la direccion puede llevar usuario y clave
        text = ask("Origen del video (ruta de archivo, URL http(s) o rtsp), no se muestra lo que escribe: ")
        save_source(text)
    except SourceError as error:
        print(f"No se pudo completar: {error}", file=sys.stderr)
        return 1
    if uses_dpapi():
        print("Origen guardado cifrado para este usuario de Windows. Tipo:", TYPE_NAMES[source_type(text)])
    else:
        print("Origen guardado en un archivo que solo puede leer este usuario (permisos 600). Tipo:",
              TYPE_NAMES[source_type(text)])
    return 0


if __name__ == "__main__":
    sys.exit(main())
