import sys
import time

# la version de python se revisa antes de importar lo demas, asi un python que no sirve da un mensaje de una linea
from scripts.revisar_python import exit_if_unsupported

exit_if_unsupported()

import uvicorn  # noqa: E402

from backend.api.app import create_app
from backend.arranque import StartupError, preflight
from backend.inferencia.modelo import select_model
from backend.inferencia.pipeline import build_pipeline
from backend.respaldo import ADMIN, START, PeriodicBackup, start_backup
from config import settings


class StopRequest:
    # lo llama POST /api/cerrar, uvicorn termina de forma ordenada y corre el cierre de la aplicacion
    def __init__(self):
        self.requested = False
        self.server = None

    def __call__(self):
        self.requested = True
        if self.server is not None:
            self.server.should_exit = True


def serve(app, stop, **options):
    # como uvicorn.run, pero con el servidor a mano para poder pedirle el cierre ordenado
    server = uvicorn.Server(uvicorn.Config(app, **options))
    stop.server = server
    try:
        server.run()
    except KeyboardInterrupt:
        pass
    if stop.requested:
        return settings.STOP_EXIT_CODE
    if not server.started:
        return settings.SERVER_STARTUP_FAILURE_EXIT_CODE
    return 0


def main():
    try:
        source = preflight()
        # la copia de inicio corre mientras se carga el modelo, antes de que se registre algun avistamiento
        backup_done = start_backup(START)
        pipeline = build_pipeline(source)
    except StartupError as error:
        print(f"No se puede iniciar el servidor: {error}", file=sys.stderr)
        # un codigo propio permite al supervisor distinguirlo de una caida cualquiera
        return settings.CONFIG_ERROR_EXIT_CODE
    # espera corta, si la copia local no termina el programa arranca igual
    wait_started = time.monotonic()
    if not backup_done.wait(settings.BACKUP_START_WAIT_SECONDS):
        print("respaldo: la copia de inicio sigue en curso, el programa arranca igual", file=sys.stderr)
    print(f"respaldo: el arranque espero {time.monotonic() - wait_started:.2f} s por la copia local", file=sys.stderr)
    # queda en el log del supervisor, que recoge lo que escribe el servidor
    print(f"imgsz: {settings.IMAGE_SIZE}", file=sys.stderr)
    print(f"modelo: {select_model()[1]}", file=sys.stderr)
    print(f"rotacion de la ficha: {settings.ROTATION_SECONDS} s", file=sys.stderr)
    # por defecto solo escucha en la direccion local, solo escucha en la red con DEXSERVATORIO_RED=1 iniciar_red.bat
    if settings.LISTEN_HOST != settings.HOST:
        print("Modo red: el servidor escucha en la red local, sin contraseña.", file=sys.stderr)
    # sin registro de accesos, una linea por cada consulta llenaria el log, los errores y avisos siguen saliendo
    # sin proxy_headers, no hay proxy delante y la ip del cliente no debe poder cambiarse con X-Forwarded-For
    # cada guardado del panel /admin deja su propia copia, en una rotacion aparte de la de inicio
    # y mientras corre hay una copia periodica, mas una al cerrar de forma ordenada
    stop = StopRequest()
    app = create_app(pipeline, on_species_saved=lambda: start_backup(ADMIN), backup=PeriodicBackup(),
                     on_stop_request=stop)
    return serve(app, stop, host=settings.LISTEN_HOST, port=settings.PORT, access_log=False, proxy_headers=False,
                 timeout_graceful_shutdown=settings.SERVER_GRACEFUL_SHUTDOWN_SECONDS)


if __name__ == "__main__":
    sys.exit(main())
