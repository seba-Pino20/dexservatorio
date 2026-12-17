import hashlib
import json
import shutil
import sqlite3
import time
from datetime import datetime, timezone
from types import SimpleNamespace

import pytest
from fastapi.testclient import TestClient

from backend.api.app import create_app
from backend.db.avistamientos import SightingRecorder
from backend.db.connection import connect, create_tables
from backend.db.especies import EDITABLE_FIELDS, _only_update_especie
from backend.db.estadisticas import connect_read_only
from backend.db.semilla import load_species
from config import settings

LOCAL = ("127.0.0.1", 50000)
OTHER = ("192.168.1.50", 50000)
WRITE_HEADERS = {settings.ADMIN_HEADER: "1"}
SWAN = "cisne_de_cuello_negro"


class FakePipeline:
    def __init__(self, birds=()):
        self.birds = list(birds)

    def start(self):
        pass

    def stop(self):
        pass

    def snapshot(self):
        return {"video_status": "ok", "fps": 0.0, "birds": list(self.birds)}


def digest(path):
    return hashlib.sha256(path.read_bytes()).hexdigest()


@pytest.fixture(autouse=True)
def real_seed_is_never_touched():
    # la semilla del repositorio, la que va en los paquetes, debe quedar con la informacion original
    before = digest(settings.SEED_PATH)
    yield
    assert digest(settings.SEED_PATH) == before


@pytest.fixture
def env(tmp_path):
    # todo con copias, la base y la semilla en una carpeta temporal
    seed = tmp_path / "semilla_especies.json"
    shutil.copy2(settings.SEED_PATH, seed)
    db = tmp_path / "base.db"
    conn = connect(db)
    create_tables(conn)
    load_species(conn, seed)
    conn.close()
    dist = tmp_path / "dist"
    dist.mkdir()
    (dist / "index.html").write_text("<html>quiosco</html>", encoding="utf-8")
    (dist / settings.ADMIN_PAGE).write_text("<html>administracion</html>", encoding="utf-8")
    return SimpleNamespace(db=db, seed=seed, dist=dist, tmp=tmp_path)


def client(env, address=LOCAL, birds=(), seed=None):
    app = create_app(FakePipeline(birds), db_path=env.db, dist_dir=env.dist, seed_path=seed or env.seed)
    return TestClient(app, client=address, base_url="http://127.0.0.1:8000")


def sheet(env, code=SWAN):
    conn = connect(env.db)
    try:
        return dict(conn.execute("SELECT * FROM especie WHERE codigo_clase = ?", (code,)).fetchone())
    finally:
        conn.close()


def new_texts(**changes):
    texts = {
        "nombre_comun": "Cisne de cuello negro",
        "nombre_cientifico": "Cygnus melancoryphus",
        "familia": "Anatidae",
        "estado_conservacion": "Preocupación Menor (LC)",
        "alimentacion": "Plantas acuáticas",
        "habitat": "Lagunas y humedales",
        "descripcion": "Texto de prueba en una copia de la base.",
    }
    texts.update(changes)
    return texts


# --- acceso ---

def test_from_this_computer_the_page_and_the_list_open(env):
    app = client(env)
    page = app.get("/admin")
    assert page.status_code == 200 and "administracion" in page.text
    data = app.get("/api/admin/especies").json()
    assert [item["codigo_clase"] for item in data["especies"]][0] == SWAN and len(data["especies"]) == 6
    assert data["limites"] == {field: settings.SPECIES_TEXT_LIMITS[field] for field in EDITABLE_FIELDS}


@pytest.mark.parametrize("network_vars", [False, True])
def test_from_the_network_everything_is_refused_even_with_the_network_variables(env, monkeypatch, network_vars):
    monkeypatch.setattr(settings, "STATS_FROM_NETWORK", network_vars)
    app = client(env, OTHER)
    for path in ("/admin", "/api/admin/especies", "/admin.html", "/ADMIN.HTML", "/admin.html.", "/admin.html%20",
                 "/%41DMIN.html", "/assets/../Admin.html"):
        response = app.get(path)
        assert response.status_code in (403, 404), (path, response.status_code)
        assert "administracion" not in response.text
    response = app.put(f"/api/admin/especies/{SWAN}", json=new_texts(), headers=WRITE_HEADERS)
    assert response.status_code == 403
    assert sheet(env)["nombre_comun"] == "Cisne de Cuello Negro"


def test_a_page_from_another_site_cannot_use_it(env):
    app = client(env)
    # otro nombre en Host, por ejemplo un sitio que apunta su dominio a 127.0.0.1
    assert app.get("/api/admin/especies", headers={"Host": "sitio.malo:8000"}).status_code == 403
    # sin la cabecera propia, con otro Origin o sin JSON, no se guarda
    url = f"/api/admin/especies/{SWAN}"
    assert app.put(url, json=new_texts()).status_code == 403
    assert app.put(url, json=new_texts(), headers={**WRITE_HEADERS, "Origin": "http://sitio.malo"}).status_code == 403
    assert app.put(url, content=json.dumps(new_texts()), headers={**WRITE_HEADERS, "Content-Type": "text/plain"}).status_code == 415
    assert sheet(env)["nombre_comun"] == "Cisne de Cuello Negro"
    ok = app.put(url, json=new_texts(), headers={**WRITE_HEADERS, "Origin": "http://localhost:8000"})
    assert ok.status_code == 200


# --- validacion ---

@pytest.mark.parametrize("changes, field", [
    ({"nombre_comun": ""}, "nombre_comun"),
    ({"nombre_comun": "   "}, "nombre_comun"),
    ({"familia": 5}, "familia"),
    ({"habitat": None}, "habitat"),
    ({"descripcion": "x" * 201}, "descripcion"),
    ({"nombre_comun": "x" * 41}, "nombre_comun"),
    ({"alimentacion": "uno\ndos"}, "alimentacion"),
    ({"codigo_clase": "otra_especie"}, "codigo_clase"),
    ({"id_especie": 9}, "id_especie"),
])
def test_invalid_texts_are_refused_and_nothing_changes(env, changes, field):
    before_db, before_seed = sheet(env), digest(env.seed)
    response = client(env).put(f"/api/admin/especies/{SWAN}", json=new_texts(**changes), headers=WRITE_HEADERS)
    assert response.status_code == 422 and field in response.json()["errores"]
    assert sheet(env) == before_db and digest(env.seed) == before_seed


def test_texts_at_the_limit_are_accepted_and_spaces_are_trimmed(env):
    texts = new_texts(descripcion="d" * 200, nombre_comun="  Cisne  ")
    response = client(env).put(f"/api/admin/especies/{SWAN}", json=texts, headers=WRITE_HEADERS)
    assert response.status_code == 200
    assert sheet(env)["descripcion"] == "d" * 200 and sheet(env)["nombre_comun"] == "Cisne"


def test_the_description_limit_is_200_and_every_seed_text_fits_in_it():
    # con la ficha al 27% del ancho, en 1366x768 entran unos 211 caracteres en el peor caso
    assert settings.SPECIES_TEXT_LIMITS["descripcion"] == 200
    seed = json.loads(settings.SEED_PATH.read_text(encoding="utf-8"))
    for item in seed:
        for field in EDITABLE_FIELDS:
            assert len(item[field]) <= settings.SPECIES_TEXT_LIMITS[field], (item["codigo_clase"], field)


def test_an_unknown_species_gives_404_and_no_species_is_added(env):
    response = client(env).put("/api/admin/especies/pinguino", json=new_texts(), headers=WRITE_HEADERS)
    assert response.status_code == 404
    conn = connect(env.db)
    assert conn.execute("SELECT COUNT(*) FROM especie").fetchone()[0] == 6
    conn.close()


# --- guardado ---

def test_saving_updates_the_database_the_seed_and_the_sheet_at_once(env):
    birds = [{"codigo_clase": SWAN, "confidence": 0.9, "thumbnail": None}]
    app = client(env, birds=birds)
    response = app.put(f"/api/admin/especies/{SWAN}", json=new_texts(nombre_comun="Cisne nuevo"), headers=WRITE_HEADERS)
    assert response.status_code == 200 and response.json()["semilla"] == "ok"
    assert sheet(env)["nombre_comun"] == "Cisne nuevo" and sheet(env)["codigo_clase"] == SWAN
    # la ficha del quiosco lo muestra en la siguiente consulta, sin reiniciar
    assert app.get("/api/aves").json()["aves"][0]["nombre_comun"] == "Cisne nuevo"
    # la semilla queda igual salvo la especie editada, con el mismo formato y sin archivos temporales
    original = json.loads(settings.SEED_PATH.read_text(encoding="utf-8"))
    saved = json.loads(env.seed.read_text(encoding="utf-8"))
    assert saved[1:] == original[1:] and saved[0]["nombre_comun"] == "Cisne nuevo"
    assert env.seed.read_bytes() == (json.dumps(saved, ensure_ascii=False, indent=2) + "\n").encode("utf-8")
    assert not list(env.tmp.glob("*.tmp"))


def test_a_new_load_of_the_seed_keeps_the_edit(env):
    client(env).put(f"/api/admin/especies/{SWAN}", json=new_texts(familia="Familia editada"), headers=WRITE_HEADERS)
    conn = connect(env.db)
    load_species(conn, env.seed)
    conn.close()
    assert sheet(env)["familia"] == "Familia editada"


def test_if_the_seed_cannot_be_written_the_database_keeps_the_change_and_it_says_so(env):
    missing = env.tmp / "no_existe" / "semilla.json"
    response = client(env, seed=missing).put(f"/api/admin/especies/{SWAN}", json=new_texts(familia="Otra"),
                                             headers=WRITE_HEADERS)
    assert response.status_code == 200 and "semilla" in response.json()["semilla"].lower()
    assert sheet(env)["familia"] == "Otra"


# --- avistamientos ---

def test_sightings_are_never_touched(env):
    recorder = SightingRecorder(connect(env.db), clock=lambda: datetime(2027, 1, 1, tzinfo=timezone.utc))
    recorder.record([SimpleNamespace(visible=True, confidence=0.9, codigo_clase=SWAN)])
    recorder.close()
    conn = connect(env.db)
    before = conn.execute("SELECT * FROM avistamiento_log").fetchall()
    conn.close()
    client(env).put(f"/api/admin/especies/{SWAN}", json=new_texts(), headers=WRITE_HEADERS)
    conn = connect(env.db)
    assert conn.execute("SELECT * FROM avistamiento_log").fetchall() == before and before
    conn.close()


def test_the_admin_connection_cannot_write_sightings_or_other_species(env):
    conn = connect(env.db)
    conn.set_authorizer(_only_update_especie)
    try:
        for sql in ("INSERT INTO avistamiento_log (id_especie, porcentaje_conf, fecha_hora) VALUES (1, 0.9, 'x')",
                    "DELETE FROM avistamiento_log", "UPDATE avistamiento_log SET porcentaje_conf = 0.1",
                    "INSERT INTO especie (codigo_clase, nombre_comun, nombre_cientifico, familia, estado_conservacion, "
                    "alimentacion, habitat, descripcion) VALUES ('a', 'a', 'a', 'a', 'a', 'a', 'a', 'a')",
                    "DELETE FROM especie", "DROP TABLE avistamiento_log"):
            with pytest.raises(sqlite3.DatabaseError):
                conn.execute(sql)
    finally:
        conn.set_authorizer(None)
        conn.close()


def test_saving_while_reading_and_recording_does_not_block(env):
    # con wal, una lectura abierta como la de estadisticas no frena el guardado, y el registro sigue despues
    old = connect(env.db)
    old.executemany("INSERT INTO avistamiento_log (id_especie, porcentaje_conf, fecha_hora) VALUES (2, 0.9, ?)",
                    [("2026-01-0%d 10:00:00" % day,) for day in range(1, 6)])
    old.commit()
    old.close()
    reader = connect_read_only(env.db)
    cursor = reader.execute("SELECT * FROM avistamiento_log")
    cursor.fetchone()
    try:
        started = time.monotonic()
        response = client(env).put(f"/api/admin/especies/{SWAN}", json=new_texts(), headers=WRITE_HEADERS)
        assert response.status_code == 200 and time.monotonic() - started < 1.0
        recorder = SightingRecorder(connect(env.db), clock=lambda: datetime(2027, 2, 1, tzinfo=timezone.utc))
        assert recorder.record([SimpleNamespace(visible=True, confidence=0.9, codigo_clase=SWAN)]) == [SWAN]
        recorder.close()
    finally:
        cursor.close()
        reader.close()
