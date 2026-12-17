import ipaddress
import sqlite3
from pathlib import Path

from fastapi import Depends, HTTPException, Request
from fastapi.responses import FileResponse, JSONResponse, PlainTextResponse, Response

from backend.db.estadisticas import build_csv, connect_read_only, csv_filename, summarize
from config import settings

# pagina de estadisticas para el personal del centro, solo lectura, no se enlaza desde la pantalla del visitante
NO_STORE = {"Cache-Control": "no-store"}
FORBIDDEN_TEXT = "La página de estadísticas solo se puede abrir desde este equipo."
UNREADABLE_TEXT = "No se pudo leer la base de avistamientos."
MISSING_PAGE_TEXT = "Falta compilar la interfaz: ejecute 'npm run build' dentro de frontend/."


def is_local(host):
    # 127.0.0.1, ::1 y la forma ipv6 de 127.0.0.1, cualquier otra cosa no es este equipo
    try:
        address = ipaddress.ip_address(host or "")
    except ValueError:
        return False
    if address.version == 6 and address.ipv4_mapped is not None:
        address = address.ipv4_mapped
    return address.is_loopback


def access_allowed(host):
    # desde la red solo con las dos variables, la del modo red y la de estadisticas
    return is_local(host) or settings.STATS_FROM_NETWORK


def scope_host(scope):
    client = scope.get("client")
    return client[0] if client else None


def require_access(request: Request):
    if not access_allowed(request.client.host if request.client else None):
        raise HTTPException(status_code=403, detail=FORBIDDEN_TEXT)


def add_stats_routes(app, db_path, dist_dir):
    # las tres rutas pasan por la misma revision de origen
    guard = [Depends(require_access)]
    page = Path(dist_dir) / settings.STATS_PAGE

    def read(action):
        # cada consulta abre su propia conexion de solo lectura y la cierra al terminar
        try:
            conn = connect_read_only(db_path)
        except sqlite3.Error:
            return None
        try:
            return action(conn)
        except sqlite3.Error:
            return None
        finally:
            conn.close()

    @app.get("/estadisticas", dependencies=guard)
    def stats_page():
        if not page.is_file():
            return PlainTextResponse(MISSING_PAGE_TEXT, status_code=503, headers=NO_STORE)
        return FileResponse(page, media_type="text/html", headers={"Cache-Control": "no-cache"})

    @app.get("/api/estadisticas", dependencies=guard)
    def stats_data():
        data = read(summarize)
        if data is None:
            return PlainTextResponse(UNREADABLE_TEXT, status_code=503, headers=NO_STORE)
        return JSONResponse(data, headers=NO_STORE)

    @app.get("/api/estadisticas.csv", dependencies=guard)
    def stats_csv():
        content = read(build_csv)
        if content is None:
            return PlainTextResponse(UNREADABLE_TEXT, status_code=503, headers=NO_STORE)
        headers = {**NO_STORE, "Content-Disposition": f'attachment; filename="{csv_filename()}"'}
        return Response(content, media_type="text/csv; charset=utf-8", headers=headers)
