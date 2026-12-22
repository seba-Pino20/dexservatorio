import json

import pytest

from backend.db.connection import connect
from backend.db.semilla import FIELDS, load_species
from config import settings
from scripts.cargar_semilla import main

EXPECTED_CODES = [
    "cisne_de_cuello_negro", "tagua_comun", "queltehue", "loica", "martin_pescador", "chucao",
]
DESCRIPTION = "Información ornitológica pendiente de validación final."


def read_seed():
    return json.loads(settings.SEED_PATH.read_text(encoding="utf-8"))


def ids_and_codes(conn):
    rows = conn.execute("SELECT id_especie, codigo_clase FROM especie ORDER BY id_especie")
    return [tuple(row) for row in rows]


def test_loads_six_species_in_model_order(conn):
    assert load_species(conn, settings.SEED_PATH) == 6
    assert [code for _, code in ids_and_codes(conn)] == EXPECTED_CODES


def test_loading_twice_does_not_duplicate_and_keeps_ids(conn):
    load_species(conn, settings.SEED_PATH)
    before = ids_and_codes(conn)
    load_species(conn, settings.SEED_PATH)
    assert ids_and_codes(conn) == before
    assert len(before) == 6


def test_changed_json_updates_row_without_adding_one(conn, tmp_path):
    load_species(conn, settings.SEED_PATH)
    id_before = ids_and_codes(conn)[0][0]
    data = read_seed()
    data[0]["familia"] = "Familia nueva"
    changed = tmp_path / "semilla.json"
    changed.write_text(json.dumps(data, ensure_ascii=False), encoding="utf-8")
    load_species(conn, changed)
    row = conn.execute(
        "SELECT id_especie, familia FROM especie WHERE codigo_clase = ?", (EXPECTED_CODES[0],)
    ).fetchone()
    assert row["familia"] == "Familia nueva"
    assert row["id_especie"] == id_before
    assert conn.execute("SELECT COUNT(*) FROM especie").fetchone()[0] == 6


def test_seed_has_six_species_with_all_fields_and_a_short_exclaimed_description():
    data = read_seed()
    assert len(data) == 6
    for item in data:
        assert set(item) == set(FIELDS)
        assert all(item[field].strip() for field in FIELDS)
        # Ya no es el texto provisional: cada especie tiene su dato curioso, una frase corta en la voz del ave
        assert item["descripcion"] != DESCRIPTION
        assert item["descripcion"].startswith("¡") and item["descripcion"].endswith("!")
        assert len(item["descripcion"].split()) <= 15


def test_text_fields_start_with_capital_letter():
    for item in read_seed():
        for field in FIELDS:
            if field != "codigo_clase":
                # los signos de apertura de la ficha infantil no cuentan, la primera letra va en mayúscula
                assert item[field].lstrip("¡¿")[0].isupper(), f"{item['codigo_clase']}.{field}"


def test_missing_field_gives_clear_error_and_loads_nothing(conn, tmp_path):
    data = read_seed()
    del data[2]["habitat"]
    bad = tmp_path / "mala.json"
    bad.write_text(json.dumps(data, ensure_ascii=False), encoding="utf-8")
    with pytest.raises(ValueError, match="queltehue"):
        load_species(conn, bad)
    assert conn.execute("SELECT COUNT(*) FROM especie").fetchone()[0] == 0


def test_load_script_can_run_twice_without_duplicates(tmp_path, monkeypatch):
    db_path = tmp_path / "datos" / "prueba.db"
    monkeypatch.setattr(settings, "DB_PATH", db_path)
    main()
    main()
    conn = connect(db_path)
    assert conn.execute("SELECT COUNT(*) FROM especie").fetchone()[0] == 6
    conn.close()


def test_swan_and_chucao_sheets_say_they_are_not_in_danger():
    # Cygnus melancoryphus, 16 proceso de clasificacion, DS 16/2020 MMA, y Scelorchilus rubecula, 14 proceso, DS 79/2018 MMA
    species = {item["codigo_clase"]: item for item in json.loads(settings.SEED_PATH.read_text(encoding="utf-8"))}
    # la ficha infantil dice Preocupación Menor (LC) con palabras simples, en la voz del ave
    assert species["cisne_de_cuello_negro"]["estado_conservacion"] == "Por ahora no estoy en peligro"
    assert species["chucao"]["estado_conservacion"] == "Por ahora no estoy en peligro"
    assert "NT" not in species["cisne_de_cuello_negro"]["estado_conservacion"]
