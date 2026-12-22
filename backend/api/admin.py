import sqlite3
import sys
from pathlib import Path

from fastapi import Depends, HTTPException, Request
from fastapi.responses import FileResponse, JSONResponse, PlainTextResponse

from backend.api.estadisticas import is_local
from backend.db.connection import connect
from backend.db.especies import EDITABLE_FIELDS, SheetError, list_sheets, update_sheet, validate_sheet
from backend.db.semilla import export_species
from config import settings

# panel de administracion para editar los textos de las fichas, solo desde este equipo y nunca desde la red
# no agrega ni borra especies, eso exige volver a entrenar el modelo, y no toca la tabla avistamiento_log
NO_STORE = {"Cache-Control": "no-store"}
FORBIDDEN_TEXT = "El panel de administración solo se puede abrir desde este equipo."
MISSING_PAGE_TEXT = "Falta compilar la interfaz: ejecute 'npm run build' dentro de frontend/."
UNREADABLE_TEXT = "No se pudo leer la base de especies."


def host_name(request):
    # nombre del equipo pedido en la cabecera Host, sin el puerto, una pagina de otro sitio no puede usar 127.0.0.1
    host = request.headers.get("host", "")
    if host.startswith("["):
        return host[1:].split("]")[0]
    return host.rsplit(":", 1)[0] if host.count(":") == 1 else host


def admin_page_allowed(scope_host):
    # a diferencia de las estadisticas, ni las variables del modo red lo abren desde otro equipo
    return is_local(scope_host)


def require_admin(request: Request):
    client = request.client.host if request.client else None
    if not admin_page_allowed(client) or host_name(request).lower() not in settings.ADMIN_HOSTS:
        raise HTTPException(status_code=403, detail=FORBIDDEN_TEXT)


def require_admin_write(request: Request):
    # contra otra pagina abierta en el mismo navegador, que no puede poner cabeceras propias sin permiso del servidor
    require_admin(request)
    if request.headers.get(settings.ADMIN_HEADER) != "1":
        raise HTTPException(status_code=403, detail=FORBIDDEN_TEXT)
    if not request.headers.get("content-type", "").lower().startswith("application/json"):
        raise HTTPException(status_code=415, detail="Se espera JSON.")
    origin = request.headers.get("origin")
    if origin and origin.split("://", 1)[-1].rsplit(":", 1)[0].strip("[]").lower() not in settings.ADMIN_HOSTS:
        raise HTTPException(status_code=403, detail=FORBIDDEN_TEXT)


def add_admin_routes(app, db_path, dist_dir, seed_path, on_saved=None):
    page = Path(dist_dir) / settings.ADMIN_PAGE

    @app.get("/admin", dependencies=[Depends(require_admin)])
    def admin_page():
        if not page.is_file():
            return PlainTextResponse(MISSING_PAGE_TEXT, status_code=503, headers=NO_STORE)
        return FileResponse(page, media_type="text/html", headers={"Cache-Control": "no-cache"})

    @app.get("/api/admin/especies", dependencies=[Depends(require_admin)])
    def species_list():
        try:
            conn = connect(db_path)
            try:
                sheets = list_sheets(conn)
            finally:
                conn.close()
        except sqlite3.Error:
            return PlainTextResponse(UNREADABLE_TEXT, status_code=503, headers=NO_STORE)
        limits = {field: settings.SPECIES_TEXT_LIMITS[field] for field in EDITABLE_FIELDS}
        return JSONResponse({"especies": sheets, "limites": limits}, headers=NO_STORE)

    @app.put("/api/admin/especies/{codigo_clase}", dependencies=[Depends(require_admin_write)])
    async def species_update(codigo_clase: str, request: Request):
        try:
            data = await request.json()
        except ValueError:
            return JSONResponse({"errores": {"_": "El cuerpo no es JSON válido."}}, status_code=400, headers=NO_STORE)
        try:
            clean = validate_sheet(data)
        except SheetError as error:
            return JSONResponse({"errores": error.errors}, status_code=422, headers=NO_STORE)
        try:
            conn = connect(db_path)
            try:
                sheet = update_sheet(conn, codigo_clase, clean)
                if sheet is None:
                    return JSONResponse({"errores": {"_": "Esa especie no existe."}}, status_code=404, headers=NO_STORE)
                # la semilla se reescribe desde la base, asi un cargar_semilla o un paquete nuevo no pierden el cambio
                try:
                    export_species(conn, seed_path)
                    seed = "ok"
                except OSError:
                    seed = "No se pudo actualizar la semilla. El cambio quedó en la base."
            finally:
                conn.close()
        except sqlite3.Error:
            return JSONResponse({"errores": {"_": "No se pudo guardar, la base está ocupada. Intente de nuevo."}},
                                status_code=503, headers=NO_STORE)
        # el respaldo corre en segundo plano, si no puede iniciar el guardado ya quedo hecho igual
        if on_saved is not None:
            try:
                on_saved()
            except Exception as error:
                print(f"respaldo: no se pudo iniciar el respaldo del panel: {error}", file=sys.stderr, flush=True)
        return JSONResponse({"especie": sheet, "semilla": seed}, headers=NO_STORE)
