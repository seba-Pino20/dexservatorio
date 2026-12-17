import sqlite3
import unicodedata

from backend.db.semilla import FIELDS
from config import settings

# los textos de la ficha que se pueden editar, el codigo de clase no, debe ser igual al del modelo
EDITABLE_FIELDS = tuple(field for field in FIELDS if field != "codigo_clase")
TABLE = "especie"


class SheetError(ValueError):
    def __init__(self, errors):
        super().__init__("; ".join(f"{field}: {text}" for field, text in errors.items()))
        self.errors = errors


# codigos de clase en el orden del modelo
def all_codes(conn):
    rows = conn.execute("SELECT codigo_clase FROM especie ORDER BY id_especie")
    return [row["codigo_clase"] for row in rows]


# nombre comun de cada especie por codigo de clase
def species_names(conn):
    rows = conn.execute("SELECT codigo_clase, nombre_comun FROM especie ORDER BY id_especie")
    return {row["codigo_clase"]: row["nombre_comun"] for row in rows}


# los datos de la ficha de una especie, o nada si el codigo no existe
def get_sheet(conn, codigo_clase):
    row = conn.execute(
        f"SELECT {', '.join(FIELDS)} FROM especie WHERE codigo_clase = ?", (codigo_clase,)
    ).fetchone()
    return dict(row) if row else None


# todas las especies con sus textos, en el orden del modelo, para el panel de administracion
def list_sheets(conn):
    rows = conn.execute(f"SELECT {', '.join(FIELDS)} FROM especie ORDER BY id_especie")
    return [dict(row) for row in rows]


def validate_sheet(data, limits=None):
    # devuelve los textos limpios o lanza SheetError con un mensaje por campo
    limits = limits or settings.SPECIES_TEXT_LIMITS
    if not isinstance(data, dict):
        raise SheetError({"_": "Se esperaba un objeto con los textos de la ficha."})
    errors = {}
    for field in data:
        if field not in EDITABLE_FIELDS:
            errors[field] = "Este campo no se puede editar."
    clean = {}
    for field in EDITABLE_FIELDS:
        value = data.get(field)
        if not isinstance(value, str):
            errors[field] = "Falta el texto." if value is None else "Debe ser texto."
            continue
        value = value.strip()
        if not value:
            errors[field] = "No puede quedar vacío."
        elif any(unicodedata.category(char).startswith("C") for char in value):
            errors[field] = "Tiene caracteres de control, como saltos de línea o tabulaciones."
        elif len(value) > limits[field]:
            errors[field] = f"Tiene {len(value)} caracteres y el máximo es {limits[field]}."
        else:
            clean[field] = value
    if errors:
        raise SheetError(errors)
    return clean


def _only_update_especie(action, table, column, database, trigger):
    # esta conexion solo puede leer y actualizar la tabla especie, nunca escribir en avistamiento_log
    if action in (sqlite3.SQLITE_READ, sqlite3.SQLITE_SELECT, sqlite3.SQLITE_FUNCTION, sqlite3.SQLITE_TRANSACTION,
                  sqlite3.SQLITE_PRAGMA):
        return sqlite3.SQLITE_OK
    if action == sqlite3.SQLITE_UPDATE and table == TABLE:
        return sqlite3.SQLITE_OK
    return sqlite3.SQLITE_DENY


def update_sheet(conn, codigo_clase, clean):
    # guarda los textos ya validados de una especie, devuelve la ficha nueva o none si la especie no existe
    sets = ", ".join(f"{field} = :{field}" for field in EDITABLE_FIELDS)
    conn.set_authorizer(_only_update_especie)
    try:
        with conn:
            cursor = conn.execute(f"UPDATE especie SET {sets} WHERE codigo_clase = :codigo_clase",
                                  {**clean, "codigo_clase": codigo_clase})
    finally:
        conn.set_authorizer(None)
    if cursor.rowcount == 0:
        return None
    return get_sheet(conn, codigo_clase)
