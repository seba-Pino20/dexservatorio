# textos de la ficha infantil en la semilla, que respeten los limites del panel de administracion y que la base los
# tome tal cual al cargar la semilla
import json

from backend.db.connection import connect, create_tables
from backend.db.semilla import FIELDS, load_species
from config import settings

EDITABLE = [field for field in FIELDS if field != "codigo_clase"]


def seed():
    return json.loads(settings.SEED_PATH.read_text(encoding="utf-8"))


def test_the_six_species_and_their_seven_texts_fit_the_admin_limits():
    species = seed()
    assert [item["codigo_clase"] for item in species] == [
        "cisne_de_cuello_negro", "tagua_comun", "queltehue", "loica", "martin_pescador", "chucao",
    ]
    assert sorted(settings.SPECIES_TEXT_LIMITS) == sorted(EDITABLE)
    for item in species:
        for field in EDITABLE:
            text = item[field]
            assert text.strip() == text and text, (item["codigo_clase"], field)
            assert len(text) <= settings.SPECIES_TEXT_LIMITS[field], (item["codigo_clase"], field, len(text))


def test_the_texts_speak_like_the_bird_with_the_two_approved_changes():
    by_code = {item["codigo_clase"]: item for item in seed()}
    for item in by_code.values():
        assert item["estado_conservacion"] == "Por ahora no estoy en peligro"
        assert item["descripcion"].startswith("¡") and item["descripcion"].endswith("!")
    assert by_code["martin_pescador"]["alimentacion"] == "¡Peces, ranas y cangrejos!"
    assert "más vivo en el macho" in by_code["loica"]["descripcion"]
    # el nombre comun, el cientifico y la familia no cambiaron
    assert by_code["cisne_de_cuello_negro"]["nombre_comun"] == "Cisne de Cuello Negro"
    assert by_code["chucao"]["nombre_cientifico"] == "Scelorchilus rubecula"
    assert by_code["tagua_comun"]["familia"] == "Rallidae"


def test_a_database_loaded_from_the_seed_has_the_same_texts(tmp_path):
    db = tmp_path / "base.db"
    conn = connect(db)
    create_tables(conn)
    load_species(conn, settings.SEED_PATH)
    rows = {row["codigo_clase"]: dict(row) for row in conn.execute(f"SELECT {', '.join(FIELDS)} FROM especie")}
    conn.close()
    for item in seed():
        for field in FIELDS:
            assert rows[item["codigo_clase"]][field] == item[field]
