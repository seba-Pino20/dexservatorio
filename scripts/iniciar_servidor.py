import sys

# la version de python se revisa antes de importar lo demas, asi un python que no sirve da un mensaje de una linea
from scripts.revisar_python import exit_if_unsupported

exit_if_unsupported()

import uvicorn  # noqa: E402

from backend.api.app import create_app
from backend.arranque import StartupError, preflight
from backend.inferencia.modelo import select_model
from backend.inferencia.pipeline import build_pipeline
from config import settings


def main():
    try:
        source = preflight()
        pipeline = build_pipeline(source)
    except StartupError as error:
        print(f"No se puede iniciar el servidor: {error}", file=sys.stderr)
        # un codigo propio permite al supervisor distinguirlo de una caida cualquiera
        return settings.CONFIG_ERROR_EXIT_CODE
    # queda en el log del supervisor, que recoge lo que escribe el servidor
    print(f"imgsz: {settings.IMAGE_SIZE}", file=sys.stderr)
    print(f"modelo: {select_model()[1]}", file=sys.stderr)
    print(f"rotacion de la ficha: {settings.ROTATION_SECONDS} s", file=sys.stderr)
    # por defecto solo escucha en la direccion local, solo escucha en la red con DEXSERVATORIO_RED=1 iniciar_red.bat
    if settings.LISTEN_HOST != settings.HOST:
        print("Modo red: el servidor escucha en la red local, sin contraseña.", file=sys.stderr)
    # sin registro de accesos, una linea por cada consulta llenaria el log, los errores y avisos siguen saliendo
    # sin proxy_headers, no hay proxy delante y la ip del cliente no debe poder cambiarse con X-Forwarded-For
    uvicorn.run(create_app(pipeline), host=settings.LISTEN_HOST, port=settings.PORT, access_log=False,
                proxy_headers=False)
    return 0


if __name__ == "__main__":
    sys.exit(main())
