import sqlite3

import pytest

from backend.db.connection import connect, create_tables


def insert_species(conn, codigo_clase="especie_prueba"):
    cursor = conn.execute(
        "INSERT INTO especie (codigo_clase, nombre_comun, nombre_cientifico, familia,"
        " estado_conservacion, alimentacion, habitat, descripcion)"
        " VALUES (?, 'Nombre', 'Nombre cientifico', 'Familia', 'LC', 'Dieta', 'Habitat', 'Descripcion')",
        (codigo_clase,),
    )
    return cursor.lastrowid


def insert_sighting(conn, id_especie, porcentaje_conf):
    conn.execute(
        "INSERT INTO avistamiento_log (id_especie, porcentaje_conf, fecha_hora)"
        " VALUES (?, ?, '2026-11-06 12:00:00')",
        (id_especie, porcentaje_conf),
    )


def column_names(conn, table):
    return [row["name"] for row in conn.execute(f"PRAGMA table_info({table})")]


def test_create_tables_creates_both_tables_with_columns(conn):
    tables = {row["name"] for row in conn.execute("SELECT name FROM sqlite_master WHERE type = 'table'")}
    assert {"especie", "avistamiento_log"} <= tables
    assert column_names(conn, "especie") == [
        "id_especie", "codigo_clase", "nombre_comun", "nombre_cientifico", "familia",
        "estado_conservacion", "alimentacion", "habitat", "descripcion",
    ]
    assert column_names(conn, "avistamiento_log") == [
        "id_avistamiento", "id_especie", "porcentaje_conf", "fecha_hora",
    ]


def test_create_tables_can_run_twice(conn):
    insert_species(conn)
    create_tables(conn)
    assert conn.execute("SELECT COUNT(*) FROM especie").fetchone()[0] == 1


def test_foreign_keys_enabled_in_every_connection(tmp_path):
    db_path = tmp_path / "prueba.db"
    for _ in range(2):
        connection = connect(db_path)
        assert connection.execute("PRAGMA foreign_keys").fetchone()[0] == 1
        connection.close()


def test_duplicate_codigo_clase_is_rejected(conn):
    insert_species(conn, "chucao")
    with pytest.raises(sqlite3.IntegrityError):
        insert_species(conn, "chucao")


@pytest.mark.parametrize("value", [-0.1, 1.1, 2, -1])
def test_porcentaje_conf_out_of_range_is_rejected(conn, value):
    id_especie = insert_species(conn)
    with pytest.raises(sqlite3.IntegrityError):
        insert_sighting(conn, id_especie, value)


@pytest.mark.parametrize("value", [0, 0.85, 1])
def test_porcentaje_conf_inside_range_is_accepted(conn, value):
    id_especie = insert_species(conn)
    insert_sighting(conn, id_especie, value)
    assert conn.execute("SELECT COUNT(*) FROM avistamiento_log").fetchone()[0] == 1


def test_invalid_foreign_key_is_rejected(conn):
    with pytest.raises(sqlite3.IntegrityError):
        insert_sighting(conn, 999, 0.8)
