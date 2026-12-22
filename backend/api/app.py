import asyncio
import json
import posixpath
from contextlib import asynccontextmanager, contextmanager
from pathlib import Path

from fastapi import FastAPI, Request
from fastapi.responses import JSONResponse, PlainTextResponse, StreamingResponse
from fastapi.staticfiles import StaticFiles

from backend.api.admin import FORBIDDEN_TEXT as ADMIN_FORBIDDEN_TEXT, add_admin_routes, admin_page_allowed, host_name
from backend.api.estadisticas import FORBIDDEN_TEXT, access_allowed, add_stats_routes, scope_host
from backend.api.imagen import no_signal_jpeg, to_data_uri
from backend.db.connection import connect
from backend.db.especies import get_sheet
from config import settings

BOUNDARY = "frame"
# por si un aviso se pierde, las transmisiones igual miran de nuevo cada este tiempo
STREAM_SAFETY_SECONDS = 0.25
PLACEHOLDER_INTERVAL_SECONDS = 1.0
TRACKING_KEEPALIVE_SECONDS = 10.0
NO_STORE = {"Cache-Control": "no-store"}
STOP_FORBIDDEN_TEXT = "El cierre solo se puede pedir desde este equipo."
# no-cache no impide guardar el archivo, obliga a preguntar al servidor si cambio antes de usarlo
HTML_CACHE_CONTROL = "no-cache"
ASSETS_CACHE_CONTROL = "public, max-age=31536000, immutable"
MISSING_FRONTEND_TEXT = "Falta compilar la interfaz: ejecute 'npm run build' dentro de frontend/."


def mjpeg_part(jpeg):
    header = f"--{BOUNDARY}\r\nContent-Type: image/jpeg\r\nContent-Length: {len(jpeg)}\r\n\r\n"
    return header.encode("ascii") + jpeg + b"\r\n"


@contextmanager
def frame_signal(pipeline):
    # un evento que se activa cada vez que el pipeline publica algo nuevo, asi las transmisiones esperan
    # en vez de preguntar cada pocos milisegundos
    loop = asyncio.get_running_loop()
    changed = asyncio.Event()

    def wake():
        try:
            loop.call_soon_threadsafe(changed.set)
        except RuntimeError:
            pass  # el servidor se esta cerrando

    unsubscribe = pipeline.subscribe(wake)
    try:
        yield changed
    finally:
        unsubscribe()


async def wait_for_change(changed, timeout):
    try:
        await asyncio.wait_for(changed.wait(), timeout)
    except asyncio.TimeoutError:
        pass


async def mjpeg_stream(pipeline):
    # cada cliente recibe el ultimo cuadro disponible y nunca el mismo dos veces
    last_id = None
    with frame_signal(pipeline) as changed:
        while True:
            # se limpia antes de mirar, si llega algo mientras se envia, no se pierde el aviso
            changed.clear()
            frame_id, jpeg = pipeline.latest_jpeg()
            if jpeg is None:
                yield mjpeg_part(no_signal_jpeg())
                await wait_for_change(changed, PLACEHOLDER_INTERVAL_SECONDS)
            elif frame_id != last_id:
                last_id = frame_id
                yield mjpeg_part(jpeg)
            else:
                await wait_for_change(changed, STREAM_SAFETY_SECONDS)


def sse_event(data):
    return ("data: " + json.dumps(data, separators=(",", ":")) + "\n\n").encode("utf-8")


async def tracking_stream(pipeline):
    # un mensaje por cada cuadro procesado, si el video se detiene, un comentario cada tanto mantiene viva la conexion
    loop = asyncio.get_running_loop()
    last_sequence = None
    last_sent = loop.time()
    with frame_signal(pipeline) as changed:
        while True:
            changed.clear()
            data = pipeline.tracking()
            if data["secuencia"] != last_sequence:
                last_sequence = data["secuencia"]
                last_sent = loop.time()
                yield sse_event(data)
                continue
            await wait_for_change(changed, STREAM_SAFETY_SECONDS)
            if loop.time() - last_sent >= TRACKING_KEEPALIVE_SECONDS:
                last_sent = loop.time()
                yield b": keepalive\n\n"


def page_name(path):
    # windows no distingue mayusculas e ignora los puntos y espacios finales del nombre, asi que
    # ESTADISTICAS.HTML o estadisticas.html. abren el mismo archivo y deben pasar por la misma revision
    return posixpath.normpath("/" + path.replace("\\", "/")).lstrip("/").rstrip(". ").casefold()


def is_stats_page(path):
    return page_name(path) == settings.STATS_PAGE.casefold()


def is_admin_page(path):
    return page_name(path) == settings.ADMIN_PAGE.casefold()


class FrontendFiles(StaticFiles):
    # index.html siempre se revalida, asi una actualizacion se ve sin ctrl+f5, tambien en el perfil del
    # navegador en quiosco, que guarda su cache, los archivos de assets llevan un hash en el nombre
    # si cambian, cambia el nombre, y pueden quedar en cache
    async def get_response(self, path, scope):
        # la pagina de estadisticas tampoco se entrega como archivo suelto a otro equipo
        if is_stats_page(path) and not access_allowed(scope_host(scope)):
            return PlainTextResponse(FORBIDDEN_TEXT, status_code=403, headers=NO_STORE)
        if is_admin_page(path) and not admin_page_allowed(scope_host(scope)):
            return PlainTextResponse(ADMIN_FORBIDDEN_TEXT, status_code=403, headers=NO_STORE)
        response = await super().get_response(path, scope)
        # en windows la ruta puede llegar con barras invertidas
        if path.replace("\\", "/").lstrip("/").startswith("assets/"):
            response.headers["Cache-Control"] = ASSETS_CACHE_CONTROL
        else:
            response.headers["Cache-Control"] = HTML_CACHE_CONTROL
        return response


def create_app(pipeline, db_path=settings.DB_PATH, dist_dir=settings.FRONTEND_DIST_DIR, seed_path=settings.SEED_PATH,
               on_species_saved=None, backup=None, on_stop_request=None):
    @asynccontextmanager
    async def lifespan(app):
        pipeline.start()
        # copia periodica mientras corre y una ultima al cerrar de forma ordenada, despues de detener el registro
        if backup is not None:
            backup.start()
        try:
            yield
        finally:
            pipeline.stop()
            if backup is not None:
                await asyncio.to_thread(backup.stop)

    # sin documentacion automatica, sus paginas cargan archivos desde internet
    app = FastAPI(title="Dexservatorio", lifespan=lifespan, docs_url=None, redoc_url=None, openapi_url=None)

    @app.get("/video")
    async def video():
        return StreamingResponse(
            mjpeg_stream(pipeline), media_type=f"multipart/x-mixed-replace; boundary={BOUNDARY}", headers=NO_STORE
        )

    @app.get("/api/seguimiento")
    async def tracking():
        # canal SSE con las pistas activas, la interfaz dibuja los anillos con esto
        return StreamingResponse(
            tracking_stream(pipeline), media_type="text/event-stream",
            headers={**NO_STORE, "X-Accel-Buffering": "no"},
        )

    @app.get("/api/aves")
    def birds():
        snapshot = pipeline.snapshot()
        # la ficha se lee de sqlite en cada consulta, con una conexion que se cierra al terminar
        conn = connect(db_path)
        try:
            items = []
            for bird in snapshot["birds"]:
                sheet = get_sheet(conn, bird["codigo_clase"])
                if sheet is None:
                    continue
                thumbnail = bird["thumbnail"]
                items.append({
                    **sheet,
                    "confianza": bird["confidence"],
                    "miniatura": to_data_uri(thumbnail) if thumbnail else None,
                })
        finally:
            conn.close()
        return JSONResponse(
            {
                "rotation_seconds": settings.ROTATION_SECONDS,
                "video_status": snapshot["video_status"],
                "fps_informativo": round(snapshot["fps"], 1),
                "aves": items,
            },
            headers=NO_STORE,
        )

    @app.get("/api/salud")
    def health():
        # solo lectura, no toca la base ni la deteccion, lo usa el supervisor
        return JSONResponse(pipeline.health(), headers=NO_STORE)

    # cierre ordenado pedido por detener_demo.bat, solo desde 127.0.0.1 y nunca desde la red, la interfaz no la usa
    if on_stop_request is not None:
        @app.post("/api/cerrar")
        async def stop_request(request: Request):
            client = request.client.host if request.client else None
            if (client != settings.HOST or host_name(request) != settings.HOST or "origin" in request.headers
                    or request.headers.get(settings.ADMIN_HEADER) != "1"):
                return PlainTextResponse(STOP_FORBIDDEN_TEXT, status_code=403, headers=NO_STORE)
            on_stop_request()
            return JSONResponse({"cerrando": True}, status_code=202, headers=NO_STORE)

    # estadisticas de los avistamientos, solo lectura y por defecto solo desde este equipo
    add_stats_routes(app, db_path, dist_dir)
    # edicion de los textos de las fichas, solo desde este equipo
    add_admin_routes(app, db_path, dist_dir, seed_path, on_species_saved)

    # los archivos estaticos se montan al final para no tapar /api ni /video
    dist_path = Path(dist_dir)
    if (dist_path / "index.html").is_file():
        app.mount("/", FrontendFiles(directory=dist_path, html=True), name="frontend")
    else:
        @app.get("/")
        def missing_frontend():
            return PlainTextResponse(MISSING_FRONTEND_TEXT, status_code=503, headers=NO_STORE)

    return app
