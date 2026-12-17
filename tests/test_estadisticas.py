import hashlib
import sqlite3
from datetime import datetime, timedelta, timezone

import pytest
from fastapi.testclient import TestClient

from backend.api import estadisticas as stats_api
from backend.api.app import create_app
from backend.db import estadisticas as stats
from backend.db.connection import connect, create_tables
from backend.db.semilla import load_species
from config import settings

CHILE = timezone(timedelta(hours=-3))
NOW = datetime(2026, 12, 8, 15, 0, 0, tzinfo=timezone.utc)
LOCAL = ("127.0.0.1", 50000)
OTHER = ("192.168.1.50", 50000)


class FakePipeline:
    def start(self):
        pass

    def stop(self):
        pass


def make_db(path, sightings=()):
    # base de prueba en una carpeta temporal, nunca la del proyecto
    conn = connect(path)
    create_tables(conn)
    load_species(conn, settings.SEED_PATH)
    ids = {row["codigo_clase"]: row["id_especie"] for row in conn.execute("SELECT id_especie, codigo_clase FROM especie")}
    with conn:
        for code, when, confidence in sightings:
            conn.execute("INSERT INTO avistamiento_log (id_especie, porcentaje_conf, fecha_hora) VALUES (?, ?, ?)",
                         (ids[code], confidence, when))
    conn.close()
    return path


SIGHTINGS = (
    ("cisne_de_cuello_negro", "2026-12-08 02:28:05", 0.853),   # 23:28 del 7 de diciembre en chile
    ("cisne_de_cuello_negro", "2026-12-08 12:10:00", 0.90),
    ("tagua_comun", "2026-12-08 12:30:00", 0.775),
    ("cisne_de_cuello_negro", "2026-12-01 13:00:00", 0.70),
    ("chucao", "2026-10-01 13:00:00", 0.95),                  # fuera de los ultimos 30 dias
)


@pytest.fixture
def empty_db(tmp_path):
    return make_db(tmp_path / "vacia.db")


@pytest.fixture
def full_db(tmp_path):
    return make_db(tmp_path / "con_datos.db", SIGHTINGS)


def digest(path):
    return hashlib.sha256(path.read_bytes()).hexdigest()


# --- lectura de solo lectura ---

def test_read_only_connection_refuses_any_write(full_db):
    before = digest(full_db)
    conn = stats.connect_read_only(full_db)
    try:
        for sql in ("INSERT INTO avistamiento_log (id_especie, porcentaje_conf, fecha_hora) VALUES (1, 0.9, '2026-12-08 00:00:00')",
                    "DELETE FROM avistamiento_log", "UPDATE especie SET nombre_comun = 'x'", "DROP TABLE especie"):
            with pytest.raises(sqlite3.OperationalError):
                conn.execute(sql)
    finally:
        conn.close()
    assert digest(full_db) == before


def test_read_only_connection_does_not_create_a_missing_database(tmp_path):
    with pytest.raises(sqlite3.OperationalError):
        stats.connect_read_only(tmp_path / "no_existe.db")
    assert not (tmp_path / "no_existe.db").exists()


def test_stats_module_has_only_select_queries():
    source = (settings.BASE_DIR / "backend" / "db" / "estadisticas.py").read_text(encoding="utf-8").upper()
    for word in ("INSERT ", "UPDATE ", "DELETE ", "DROP ", "CREATE ", "ALTER ", "COMMIT", "EXECUTESCRIPT"):
        assert word not in source, word


# --- resumen ---

def summary_of(path, **kwargs):
    conn = stats.connect_read_only(path)
    try:
        return stats.summarize(conn, now=NOW, tz=CHILE, **kwargs)
    finally:
        conn.close()


def test_empty_database_gives_zeros_and_no_most_seen(empty_db):
    data = summary_of(empty_db)
    assert data["total"] == 0 and data["especies_distintas"] == 0
    assert data["mas_vista"] is None and data["ultimo"] is None and data["ultimos"] == []
    assert len(data["por_especie"]) == 6 and all(item["cantidad"] == 0 for item in data["por_especie"])
    assert len(data["por_hora"]) == 24 and all(item["cantidad"] == 0 for item in data["por_hora"])
    assert len(data["por_dia"]) == 30 and all(item["cantidad"] == 0 for item in data["por_dia"])


def test_cards_count_everything_in_the_database(full_db):
    data = summary_of(full_db)
    assert data["total"] == 5 and data["especies_distintas"] == 3 and data["especies_en_catalogo"] == 6
    assert data["mas_vista"] == {"nombre": "Cisne de Cuello Negro", "cantidad": 3}
    assert data["ultimo"] == {"especie": "Tagua Común", "fecha": "08-12-2026", "hora": "09:30:00"}


def test_hours_and_days_are_in_local_time(full_db):
    data = summary_of(full_db)
    hours = {item["hora"]: item["cantidad"] for item in data["por_hora"]}
    # 02:28 utc son las 23:28 en chile, 12:10 y 12:30 utc son las 9, 13:00 utc son las 10
    assert hours[23] == 1 and hours[9] == 2 and hours[10] == 2 and sum(hours.values()) == 5
    days = {item["fecha"]: item["cantidad"] for item in data["por_dia"]}
    assert days["2026-12-07"] == 1 and days["2026-12-08"] == 2 and days["2026-12-01"] == 1
    assert data["zona_horaria"] == "UTC-03:00"


def test_days_without_sightings_are_kept_with_zero_and_in_order(full_db):
    data = summary_of(full_db)
    days = data["por_dia"]
    assert len(days) == 30 and days[0]["fecha"] == "2026-11-09" and days[-1]["fecha"] == "2026-12-08"
    assert days[-1]["etiqueta"] == "08-12"
    assert sum(1 for item in days if item["cantidad"] == 0) == 27
    # el avistamiento de octubre cuenta en el total pero no entra en los ultimos 30 dias
    assert sum(item["cantidad"] for item in days) == 4


def test_recent_table_is_newest_first_and_limited(full_db):
    data = summary_of(full_db, recent=2)
    assert [row["especie"] for row in data["ultimos"]] == ["Tagua Común", "Cisne de Cuello Negro"]
    assert data["ultimos"][0] == {"especie": "Tagua Común", "fecha": "08-12-2026", "hora": "09:30:00"}


def test_ties_go_to_the_first_species_of_the_catalog(tmp_path):
    path = make_db(tmp_path / "empate.db", (("tagua_comun", "2026-12-08 12:00:00", 0.8),
                                            ("cisne_de_cuello_negro", "2026-12-08 13:00:00", 0.8)))
    assert summary_of(path)["mas_vista"]["nombre"] == "Cisne de Cuello Negro"


def test_utc_offset_text():
    assert stats.utc_offset_text(NOW.astimezone(CHILE)) == "UTC-03:00"
    assert stats.utc_offset_text(NOW) == "UTC+00:00"
    assert stats.utc_offset_text(NOW.astimezone(timezone(timedelta(hours=5, minutes=30)))) == "UTC+05:30"


# --- csv ---

def csv_of(path):
    conn = stats.connect_read_only(path)
    try:
        return stats.build_csv(conn, tz=CHILE)
    finally:
        conn.close()


def test_csv_is_for_excel_in_spanish(full_db):
    content = csv_of(full_db)
    assert content.startswith(b"\xef\xbb\xbf")
    text = content.decode("utf-8-sig")
    lines = text.split("\r\n")
    assert lines[0] == "Especie;Nombre científico;Fecha;Hora;Confianza (%)"
    assert lines[-1] == "" and "\n" not in text.replace("\r\n", "")
    rows = [line.split(";") for line in lines[1:-1]]
    assert len(rows) == 5
    # del mas antiguo al mas nuevo, con fecha dd-mm-aaaa, hora local y coma decimal
    assert rows[0] == ["Chucao", "Scelorchilus rubecula", "01-10-2026", "10:00:00", "95,0"]
    assert rows[-1] == ["Tagua Común", "Fulica armillata", "08-12-2026", "09:30:00", "77,5"]
    assert ["Cisne de Cuello Negro", "Cygnus melancoryphus", "07-12-2026", "23:28:05", "85,3"] in rows


def test_empty_csv_has_only_the_header(empty_db):
    assert csv_of(empty_db).decode("utf-8-sig") == "Especie;Nombre científico;Fecha;Hora;Confianza (%)\r\n"


def test_csv_filename_uses_the_local_date():
    assert stats.csv_filename(datetime(2026, 12, 8, 2, 0, tzinfo=timezone.utc), CHILE) == "avistamientos_2026-12-07.csv"


# --- acceso y rutas ---

@pytest.fixture
def dist(tmp_path):
    folder = tmp_path / "dist"
    folder.mkdir()
    (folder / "index.html").write_text("<html>tótem</html>", encoding="utf-8")
    (folder / settings.STATS_PAGE).write_text("<html>estadisticas</html>", encoding="utf-8")
    return folder


def client(db, dist, address):
    return TestClient(create_app(FakePipeline(), db_path=db, dist_dir=dist), client=address)


ROUTES = ("/estadisticas", "/api/estadisticas", "/api/estadisticas.csv", "/estadisticas.html")


@pytest.mark.parametrize("host", ["127.0.0.1", "::1", "::ffff:127.0.0.1", "127.0.0.2"])
def test_local_addresses_are_this_computer(host):
    assert stats_api.is_local(host)


@pytest.mark.parametrize("host", ["192.168.1.50", "10.0.0.2", "172.17.0.1", "testclient", "", None, "::ffff:10.0.0.1"])
def test_other_addresses_are_not(host):
    assert not stats_api.is_local(host)


@pytest.mark.parametrize("route", ROUTES)
def test_every_stats_route_answers_this_computer(full_db, dist, route):
    assert client(full_db, dist, LOCAL).get(route).status_code == 200


@pytest.mark.parametrize("route", ROUTES)
def test_every_stats_route_refuses_another_computer_by_default(full_db, dist, route, monkeypatch):
    monkeypatch.setattr(settings, "STATS_FROM_NETWORK", False)
    response = client(full_db, dist, OTHER).get(route)
    assert response.status_code == 403
    assert "Cisne" not in response.text and "Especie;" not in response.text


def test_the_visitor_screen_still_answers_another_computer(full_db, dist, monkeypatch):
    monkeypatch.setattr(settings, "STATS_FROM_NETWORK", False)
    assert client(full_db, dist, OTHER).get("/").status_code == 200


@pytest.mark.parametrize("route", ROUTES)
def test_network_access_needs_the_variable(full_db, dist, route, monkeypatch):
    monkeypatch.setattr(settings, "STATS_FROM_NETWORK", True)
    assert client(full_db, dist, OTHER).get(route).status_code == 200


def test_network_access_needs_both_variables():
    both = {settings.NETWORK_ENV: "1", settings.STATS_NETWORK_ENV: "1"}
    assert settings.resolve_stats_from_network(both)
    assert not settings.resolve_stats_from_network({settings.STATS_NETWORK_ENV: "1"})
    assert not settings.resolve_stats_from_network({settings.NETWORK_ENV: "1"})
    assert not settings.resolve_stats_from_network({})
    assert settings.STATS_NETWORK_ENV == "DEXSERVATORIO_ESTADISTICAS_RED"


def test_json_and_csv_responses(full_db, dist):
    app = client(full_db, dist, LOCAL)
    data = app.get("/api/estadisticas")
    assert data.headers["cache-control"] == "no-store" and data.json()["total"] == 5
    csv_response = app.get("/api/estadisticas.csv")
    assert csv_response.headers["content-type"] == "text/csv; charset=utf-8"
    assert csv_response.headers["content-disposition"].startswith('attachment; filename="avistamientos_')
    assert csv_response.content.startswith(b"\xef\xbb\xbf")
    page = app.get("/estadisticas")
    assert page.text == "<html>estadisticas</html>" and page.headers["cache-control"] == "no-cache"


@pytest.mark.parametrize("path", ["/estadisticas.html", "/ESTADISTICAS.HTML", "/Estadisticas.html",
                                  "/estadisticas.html.", "/estadisticas.html%20", "/estadisticas.html.%20.",
                                  "/%45STADISTICAS.HTML", "/%65stadisticas.html", "/./estadisticas.html",
                                  "/assets/../ESTADISTICAS.HTML"])
def test_the_stats_page_file_is_refused_from_the_network_in_any_spelling(full_db, dist, path):
    # en windows esas variantes abren el mismo archivo, antes respondian 200 desde otro equipo
    response = client(full_db, dist, OTHER).get(path)
    assert response.status_code in (403, 404), (path, response.status_code)
    assert "<html" not in response.text.lower()


def test_the_stats_page_file_still_opens_from_this_computer(full_db, dist):
    assert client(full_db, dist, LOCAL).get("/estadisticas.html").status_code == 200


def test_requests_never_change_the_database(full_db, dist):
    before = digest(full_db)
    app = client(full_db, dist, LOCAL)
    for _ in range(3):
        for route in ROUTES:
            app.get(route)
    assert digest(full_db) == before
    assert not list(full_db.parent.glob("*.db-journal"))
    # con wal una conexion de solo lectura deja un -wal vacio que no puede borrar, vacio quiere decir que no escribio
    assert all(path.stat().st_size == 0 for path in full_db.parent.glob("*.db-wal"))


def test_missing_database_gives_503_without_its_path(tmp_path, dist):
    app = client(tmp_path / "no_existe.db", dist, LOCAL)
    for route in ("/api/estadisticas", "/api/estadisticas.csv"):
        response = app.get(route)
        assert response.status_code == 503 and "no_existe" not in response.text and str(tmp_path) not in response.text
    assert not (tmp_path / "no_existe.db").exists()


def test_page_without_build_says_how_to_build_it(full_db, tmp_path):
    folder = tmp_path / "sin_estadisticas"
    folder.mkdir()
    (folder / "index.html").write_text("<html></html>", encoding="utf-8")
    response = client(full_db, folder, LOCAL).get("/estadisticas")
    assert response.status_code == 503 and "npm run build" in response.text


def test_empty_database_through_the_api(empty_db, dist):
    data = client(empty_db, dist, LOCAL).get("/api/estadisticas").json()
    assert data["total"] == 0 and data["mas_vista"] is None and len(data["por_dia"]) == 30
