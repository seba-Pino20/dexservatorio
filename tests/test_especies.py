import json

from backend.db.especies import all_codes, get_sheet, species_names
from backend.db.semilla import FIELDS, load_species
from config import settings


def test_codes_and_names_follow_the_seed_order(conn):
    load_species(conn, settings.SEED_PATH)
    seed = json.loads(settings.SEED_PATH.read_text(encoding="utf-8"))
    assert all_codes(conn) == [item["codigo_clase"] for item in seed]
    assert species_names(conn)["martin_pescador"] == "Martín Pescador Grande"


def test_sheet_has_every_field_of_the_species(conn):
    load_species(conn, settings.SEED_PATH)
    sheet = get_sheet(conn, "loica")
    assert list(sheet) == list(FIELDS)
    assert sheet["nombre_cientifico"] == "Leistes loyca"


def test_unknown_species_has_no_sheet(conn):
    load_species(conn, settings.SEED_PATH)
    assert get_sheet(conn, "ave_desconocida") is None
