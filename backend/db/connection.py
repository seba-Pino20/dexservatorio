import sqlite3
from pathlib import Path

from config import settings

SCHEMA_PATH = Path(__file__).with_name("schema.sql")


def connect(db_path):
    # espera corta si la base esta ocupada, con la de 5 s por defecto la inferencia quedaba congelada
    conn = sqlite3.connect(db_path, timeout=settings.DB_BUSY_TIMEOUT_SECONDS)
    # sqlite trae las claves foraneas apagadas, hay que activarlas en cada conexion
    conn.execute("PRAGMA foreign_keys = ON")
    # con wal las lecturas, por ejemplo la pagina de estadisticas, no bloquean al registro de avistamientos
    # el modo queda guardado en la base, repetirlo no cambia nada
    conn.execute("PRAGMA journal_mode = WAL")
    conn.row_factory = sqlite3.Row
    return conn


# el esquema esta en schema.sql, es seguro repetirlo
def create_tables(conn):
    conn.executescript(SCHEMA_PATH.read_text(encoding="utf-8"))
