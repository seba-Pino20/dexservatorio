import json
import shutil
import sqlite3
import threading
import time
from datetime import datetime, timedelta

import pytest

from backend import respaldo
from backend.db.connection import connect, create_tables
from backend.db.semilla import load_species
from config import settings

NOW = datetime(2026, 12, 18, 10, 0, 0)


@pytest.fixture
def env(tmp_path):
    # base y semilla de prueba, nunca las reales
    seed = tmp_path / "semilla_especies.json"
    shutil.copy2(settings.SEED_PATH, seed)
    db = tmp_path / "dexservatorio.db"
    conn = connect(db)
    create_tables(conn)
    load_species(conn, seed)
    conn.close()
    return {"db_path": db, "seed_path": seed, "local_root": tmp_path / "respaldos"}


def sightings(db):
    conn = sqlite3.connect(db)
    try:
        return conn.execute("SELECT COUNT(*) FROM avistamiento_log").fetchone()[0]
    finally:
        conn.close()


def add_sighting(conn, codigo_clase="queltehue"):
    conn.execute("INSERT INTO avistamiento_log (id_especie, porcentaje_conf, fecha_hora) "
                 "SELECT id_especie, 0.9, '2026-12-18 13:00:00' FROM especie WHERE codigo_clase = ?", (codigo_clase,))
    conn.commit()


def names(folder):
    return [path.name for path in respaldo.list_copies(folder)]


def test_copy_has_a_verified_database_and_the_seed_in_one_file(env):
    copy = respaldo.make_copy(env["db_path"], env["seed_path"], env["local_root"] / "inicio", NOW)
    assert copy.name == "20261218-100000"
    assert sorted(path.name for path in copy.iterdir()) == ["dexservatorio.db", "semilla_especies.json"]
    respaldo.check_copy(copy)
    assert json.loads((copy / "semilla_especies.json").read_text(encoding="utf-8")) == \
        json.loads(env["seed_path"].read_text(encoding="utf-8"))


def test_online_copy_with_the_program_writing_in_wal_mode(env):
    # una conexion abierta del registrador, como con el programa encendido, no impide la copia
    writer = connect(env["db_path"])
    try:
        add_sighting(writer, "loica")
        assert writer.execute("PRAGMA journal_mode").fetchone()[0] == "wal"
        copy = respaldo.make_copy(env["db_path"], env["seed_path"], env["local_root"] / "admin", NOW)
    finally:
        writer.close()
    assert sightings(copy / "dexservatorio.db") == 1


def test_start_copy_is_skipped_within_the_hour_and_restarts_do_not_multiply(env):
    for minutes in (0, 5, 30, 59):
        respaldo.run_backup("inicio", now=NOW + timedelta(minutes=minutes), **env)
    assert names(env["local_root"] / "inicio") == ["20261218-100000"]
    respaldo.run_backup("inicio", now=NOW + timedelta(minutes=61), **env)
    assert names(env["local_root"] / "inicio") == ["20261218-100000", "20261218-110100"]


def test_a_copy_dated_in_the_future_does_not_block_a_new_one(env):
    respaldo.run_backup("inicio", now=NOW + timedelta(days=1), **env)
    respaldo.run_backup("inicio", now=NOW, **env)
    assert len(names(env["local_root"] / "inicio")) == 2


def test_each_rotation_keeps_seven_and_start_never_removes_admin_copies(env):
    for number in range(3):
        respaldo.run_backup("admin", now=NOW + timedelta(seconds=number), **env)
    for hours in range(1, 11):
        respaldo.run_backup("inicio", now=NOW + timedelta(hours=hours), **env)
    assert len(names(env["local_root"] / "inicio")) == 7
    assert names(env["local_root"] / "inicio")[0] == "20261218-140000"
    assert names(env["local_root"] / "admin") == ["20261218-100000", "20261218-100001", "20261218-100002"]


def test_admin_copies_have_no_hour_rule_and_same_second_saves_do_not_collide(env):
    for _ in range(3):
        respaldo.run_backup("admin", now=NOW, **env)
    assert names(env["local_root"] / "admin") == ["20261218-100000", "20261218-100000-2", "20261218-100000-3"]


def test_a_bad_copy_is_discarded_logged_and_never_replaces_good_ones(env, capsys):
    for hours in range(7):
        respaldo.run_backup("inicio", now=NOW + timedelta(hours=hours), **env)
    before = names(env["local_root"] / "inicio")

    def broken(folder):
        raise respaldo.BackupError("no pasa integrity_check")

    result = respaldo.run_backup("inicio", now=NOW + timedelta(hours=8), check=broken, **env)
    assert result["local"] == "error"
    assert names(env["local_root"] / "inicio") == before
    assert not list((env["local_root"] / "inicio").glob("*.tmp"))
    assert "no pasa integrity_check" in capsys.readouterr().err


def test_check_copy_rejects_a_damaged_database(env):
    copy = respaldo.make_copy(env["db_path"], env["seed_path"], env["local_root"] / "inicio", NOW)
    data = bytearray((copy / "dexservatorio.db").read_bytes())
    data[100:4096] = b"\xff" * (4096 - 100)
    (copy / "dexservatorio.db").write_bytes(bytes(data))
    with pytest.raises(respaldo.BackupError):
        respaldo.check_copy(copy)


def test_a_missing_database_never_stops_the_program(env, capsys):
    env["db_path"] = env["db_path"].with_name("no_existe.db")
    result = respaldo.run_backup("admin", now=NOW, **env)
    assert result["local"] == "error"
    assert "no se pudo hacer la copia local" in capsys.readouterr().err


def test_network_gets_both_rotations_and_keeps_seven(env, tmp_path):
    remote = tmp_path / "nas"
    for hours in range(9):
        respaldo.run_backup("inicio", now=NOW + timedelta(hours=hours), remote_root=remote, **env)
    respaldo.run_backup("admin", now=NOW, remote_root=remote, **env)
    assert names(remote / "inicio") == names(env["local_root"] / "inicio")
    assert len(names(remote / "inicio")) == 7
    assert names(remote / "admin") == ["20261218-100000"]
    respaldo.check_copy(remote / "admin" / "20261218-100000")


def test_network_down_keeps_the_local_copy_and_sends_the_pending_ones_later(env, tmp_path, capsys):
    blocked = tmp_path / "nas_apagado"
    blocked.write_text("un archivo en lugar de carpeta hace fallar la copia", encoding="utf-8")
    result = respaldo.run_backup("inicio", now=NOW, remote_root=blocked, **env)
    respaldo.run_backup("admin", now=NOW, remote_root=blocked, **env)
    assert result["red"] == "error" and result["local"] == "20261218-100000"
    assert "se reenvia en el proximo respaldo" in capsys.readouterr().err
    remote = tmp_path / "nas"
    result = respaldo.run_backup("inicio", now=NOW + timedelta(minutes=10), remote_root=remote, **env)
    assert result["local"] == "reciente"
    assert sorted(result["red"]) == ["admin/20261218-100000", "inicio/20261218-100000"]


def test_a_hanging_network_is_cut_at_the_timeout(env, tmp_path, monkeypatch):
    release = threading.Event()

    def hang(local, remote_folder):
        release.wait(5)

    monkeypatch.setattr(respaldo, "send_copy", hang)
    started = time.monotonic()
    result = respaldo.run_backup("admin", now=NOW, remote_root=tmp_path / "nas", timeout=0.3, **env)
    elapsed = time.monotonic() - started
    release.set()
    assert result["red"] == "error" and result["local"] == "20261218-100000"
    assert elapsed < 1.5


def test_start_backup_marks_the_local_part_before_the_network_finishes(env, tmp_path, monkeypatch):
    release = threading.Event()

    def slow(local, remote_folder):
        release.wait(5)
        return True

    monkeypatch.setattr(respaldo, "send_copy", slow)
    done = respaldo.start_backup("admin", remote_root=tmp_path / "nas", now=NOW, **env)
    assert done.wait(3)
    assert names(env["local_root"] / "admin") == ["20261218-100000"]
    release.set()


def test_resolve_backup_network():
    assert settings.resolve_backup_network({}) is None
    assert settings.resolve_backup_network({settings.BACKUP_NETWORK_ENV: "  "}) is None
    path = settings.resolve_backup_network({settings.BACKUP_NETWORK_ENV: r'"\\NAS\respaldos\dexservatorio"'})
    assert str(path) == r"\\NAS\respaldos\dexservatorio"


def test_an_empty_database_is_not_a_valid_copy(env, tmp_path):
    folder = tmp_path / "vacia"
    folder.mkdir()
    sqlite3.connect(folder / "dexservatorio.db").close()
    shutil.copy2(env["seed_path"], folder / "semilla_especies.json")
    with pytest.raises(respaldo.BackupError, match="no se puede leer|no tiene especies"):
        respaldo.check_copy(folder)


# --- llamadas desde el panel /admin y desde el arranque ---

class FakePipeline:
    def start(self):
        pass

    def stop(self):
        pass


def admin_client(env, tmp_path, on_saved):
    from fastapi.testclient import TestClient

    from backend.api.app import create_app

    dist = tmp_path / "dist"
    dist.mkdir()
    app = create_app(FakePipeline(), db_path=env["db_path"], dist_dir=dist, seed_path=env["seed_path"],
                     on_species_saved=on_saved)
    return TestClient(app, client=("127.0.0.1", 50000), base_url="http://127.0.0.1:8000")


TEXTS = {
    "nombre_comun": "Cisne de cuello negro",
    "nombre_cientifico": "Cygnus melancoryphus",
    "familia": "Anatidae",
    "estado_conservacion": "Preocupación Menor (LC)",
    "alimentacion": "Plantas acuáticas",
    "habitat": "Lagunas y humedales",
    "descripcion": "Texto editado en una copia de la base.",
}
WRITE = {settings.ADMIN_HEADER: "1"}


def test_a_good_admin_save_starts_an_admin_backup(env, tmp_path):
    calls = []
    client = admin_client(env, tmp_path, lambda: calls.append("admin"))
    response = client.put("/api/admin/especies/cisne_de_cuello_negro", json=TEXTS, headers=WRITE)
    assert response.status_code == 200 and calls == ["admin"]


def test_a_refused_admin_save_starts_no_backup(env, tmp_path):
    calls = []
    client = admin_client(env, tmp_path, lambda: calls.append("admin"))
    assert client.put("/api/admin/especies/no_existe", json=TEXTS, headers=WRITE).status_code == 404
    assert client.put("/api/admin/especies/cisne_de_cuello_negro", json={**TEXTS, "familia": ""},
                      headers=WRITE).status_code == 422
    assert calls == []


def test_a_failing_backup_never_breaks_the_admin_save(env, tmp_path, capsys):
    def broken():
        raise RuntimeError("sin hilos")

    client = admin_client(env, tmp_path, broken)
    response = client.put("/api/admin/especies/cisne_de_cuello_negro", json=TEXTS, headers=WRITE)
    assert response.status_code == 200 and response.json()["especie"]["descripcion"] == TEXTS["descripcion"]
    assert "no se pudo iniciar el respaldo del panel" in capsys.readouterr().err


def test_admin_backup_with_the_real_hook_copies_the_edited_sheet(env, tmp_path):
    done = []

    def hook():
        done.append(respaldo.start_backup("admin", remote_root=False, now=NOW, **env))

    client = admin_client(env, tmp_path, hook)
    client.put("/api/admin/especies/cisne_de_cuello_negro", json=TEXTS, headers=WRITE)
    assert done[0].wait(5)
    copy = env["local_root"] / "admin" / "20261218-100000"
    conn = sqlite3.connect(copy / "dexservatorio.db")
    try:
        text = conn.execute("SELECT descripcion FROM especie WHERE codigo_clase = 'cisne_de_cuello_negro'").fetchone()[0]
    finally:
        conn.close()
    assert text == TEXTS["descripcion"]
    seed = json.loads((copy / "semilla_especies.json").read_text(encoding="utf-8"))
    assert seed[0]["descripcion"] == TEXTS["descripcion"]


def test_startup_starts_the_backup_before_building_the_pipeline_and_waits_at_most_the_limit(monkeypatch, capsys):
    from scripts import iniciar_servidor

    order = []
    never = threading.Event()
    monkeypatch.setattr(iniciar_servidor, "preflight", lambda: order.append("preflight") or "origen")
    monkeypatch.setattr(iniciar_servidor, "start_backup", lambda kind: order.append(kind) or never)
    monkeypatch.setattr(iniciar_servidor, "build_pipeline", lambda source: order.append("pipeline") or object())
    monkeypatch.setattr(iniciar_servidor, "create_app", lambda pipeline, **kwargs: order.append("app") or kwargs)
    monkeypatch.setattr(iniciar_servidor, "serve", lambda app, stop, **kwargs: order.append(sorted(app)) or order.append(kwargs) or 0)
    monkeypatch.setattr(settings, "BACKUP_START_WAIT_SECONDS", 0.2)
    started = time.monotonic()
    assert iniciar_servidor.main() == 0
    assert time.monotonic() - started < 1.5
    assert order[:5] == ["preflight", "inicio", "pipeline", "app", ["backup", "on_species_saved", "on_stop_request"]]
    assert order[5]["timeout_graceful_shutdown"] == settings.SERVER_GRACEFUL_SHUTDOWN_SECONDS
    assert "el programa arranca igual" in capsys.readouterr().err


def test_limpiar_demo_keeps_the_backups_and_deletes_the_rest_of_the_data_folder(tmp_path):
    from scripts import limpiar_demo

    env = {"USERPROFILE": str(tmp_path), "LOCALAPPDATA": str(tmp_path / "local"), "TEMP": str(tmp_path / "temp")}
    data = tmp_path / "local" / "Dexservatorio"
    (data / "logs").mkdir(parents=True)
    (data / "logs" / "supervisor.log").write_text("x" * 100, encoding="utf-8")
    (data / "origen.bin").write_bytes(b"cifrado")
    copy = data / "respaldos" / "admin" / "20261218-100000"
    copy.mkdir(parents=True)
    (copy / "dexservatorio.db").write_bytes(b"base")
    item = limpiar_demo.data_dir_item(env)
    assert "Se conservan los respaldos" in item.detail and item.keep == ("respaldos",)
    lines = []
    freed = limpiar_demo.delete([item], out=lines.append)
    assert [path.name for path in data.iterdir()] == ["respaldos"]
    assert (copy / "dexservatorio.db").read_bytes() == b"base"
    assert freed == 107 and "se conservan: respaldos" in lines[0]


# --- copia periodica y copia al cerrar ---

def changed(env, codigo_clase="loica"):
    conn = connect(env["db_path"])
    try:
        add_sighting(conn, codigo_clase)
    finally:
        conn.close()


def test_periodic_copy_is_skipped_when_nothing_changed_since_any_copy(env, capsys):
    respaldo.run_backup("inicio", now=NOW, **env)
    result = respaldo.run_backup("periodica", now=NOW + timedelta(hours=6), **env)
    assert result["local"] == "sin cambios" and names(env["local_root"] / "periodica") == []
    assert "la base no cambio desde inicio/20261218-100000" in capsys.readouterr().err


def test_periodic_copy_is_made_after_a_new_sighting_or_a_seed_change(env):
    respaldo.run_backup("inicio", now=NOW, **env)
    changed(env)
    assert respaldo.run_backup("periodica", now=NOW + timedelta(hours=6), **env)["local"] == "20261218-160000"
    assert respaldo.run_backup("periodica", now=NOW + timedelta(hours=12), **env)["local"] == "sin cambios"
    env["seed_path"].write_text(env["seed_path"].read_text(encoding="utf-8") + "\n", encoding="utf-8")
    assert respaldo.run_backup("periodica", now=NOW + timedelta(hours=18), **env)["local"] == "20261219-040000"


def test_periodic_rotation_keeps_twelve_and_never_touches_start_or_admin(env, tmp_path):
    remote = tmp_path / "nas"
    respaldo.run_backup("inicio", now=NOW, remote_root=remote, **env)
    respaldo.run_backup("admin", now=NOW, remote_root=remote, **env)
    for number in range(15):
        changed(env)
        respaldo.run_backup("periodica", now=NOW + timedelta(hours=6 * (number + 1)), remote_root=remote, **env)
    assert len(names(env["local_root"] / "periodica")) == 12
    assert names(remote / "periodica") == names(env["local_root"] / "periodica")
    assert names(env["local_root"] / "inicio") == ["20261218-100000"] == names(remote / "inicio")
    assert names(env["local_root"] / "admin") == ["20261218-100000"] == names(remote / "admin")


def test_the_periodic_thread_copies_while_running_and_stops(env):
    respaldo.run_backup("inicio", now=NOW, **env)
    changed(env)
    backup = respaldo.PeriodicBackup(interval=0.3, shutdown_limit=1, remote_root=False, **env)
    backup.start()
    deadline = time.monotonic() + 5
    while not names(env["local_root"] / "periodica") and time.monotonic() < deadline:
        time.sleep(0.05)
    assert len(names(env["local_root"] / "periodica")) == 1
    backup.stop()
    time.sleep(0.6)
    # sin cambios nuevos, ni el hilo ni la copia al cerrar agregan otra
    assert len(names(env["local_root"] / "periodica")) == 1


def test_shutdown_copy_is_local_and_never_waits_more_than_the_limit(env, tmp_path, monkeypatch):
    release = threading.Event()

    def hang(local, remote_folder):
        release.wait(10)

    monkeypatch.setattr(respaldo, "send_copy", hang)
    respaldo.run_backup("inicio", now=NOW, **env)
    changed(env)
    backup = respaldo.PeriodicBackup(interval=3600, shutdown_limit=0.5, remote_root=tmp_path / "nas", **env)
    backup.start()
    started = time.monotonic()
    backup.stop()
    elapsed = time.monotonic() - started
    release.set()
    assert elapsed < 1.2
    assert len(names(env["local_root"] / "periodica")) == 1


def test_a_shutdown_copy_not_sent_in_time_is_sent_at_the_next_start(env, tmp_path, monkeypatch):
    real_send = respaldo.send_copy
    release = threading.Event()
    monkeypatch.setattr(respaldo, "send_copy", lambda local, remote_folder: release.wait(10))
    respaldo.run_backup("inicio", now=NOW, **env)
    changed(env)
    respaldo.PeriodicBackup(interval=3600, shutdown_limit=0.5, remote_root=tmp_path / "nas", **env).stop()
    release.set()
    monkeypatch.setattr(respaldo, "send_copy", real_send)
    pending = names(env["local_root"] / "periodica")
    result = respaldo.run_backup("inicio", now=NOW + timedelta(minutes=5), remote_root=tmp_path / "nas", **env)
    assert result["local"] == "reciente"
    assert f"periodica/{pending[0]}" in result["red"]


def test_shutdown_copy_does_not_wait_for_another_backup_past_the_limit(env, capsys):
    respaldo._lock.acquire()
    try:
        started = time.monotonic()
        respaldo.PeriodicBackup(interval=3600, shutdown_limit=0.3, remote_root=False, **env).stop()
        elapsed = time.monotonic() - started
        # el hilo escribe su aviso justo cuando el cierre ya dejo de esperarlo
        time.sleep(0.3)
    finally:
        respaldo._lock.release()
    assert elapsed < 1
    assert "hay otro respaldo en curso" in capsys.readouterr().err


def test_resolve_backup_period():
    assert settings.resolve_backup_period({}) == 6 * 60 * 60
    assert settings.resolve_backup_period({settings.BACKUP_PERIODIC_ENV: "30"}) == 30
    assert settings.resolve_backup_period({settings.BACKUP_PERIODIC_ENV: "1"}) == settings.BACKUP_PERIODIC_MIN_SECONDS
    assert settings.resolve_backup_period({settings.BACKUP_PERIODIC_ENV: "abc"}) == 6 * 60 * 60


class FakeBackup:
    def __init__(self, events):
        self.events = events

    def start(self):
        self.events.append("respaldo inicia")

    def stop(self):
        self.events.append("respaldo al cerrar")


def test_lifespan_starts_the_periodic_backup_and_copies_after_stopping_the_pipeline(env, tmp_path):
    from fastapi.testclient import TestClient

    from backend.api.app import create_app

    events = []

    class Pipeline:
        def start(self):
            events.append("pipeline inicia")

        def stop(self):
            events.append("pipeline se detiene")

    dist = tmp_path / "dist"
    dist.mkdir()
    app = create_app(Pipeline(), db_path=env["db_path"], dist_dir=dist, seed_path=env["seed_path"],
                     backup=FakeBackup(events))
    with TestClient(app, client=("127.0.0.1", 50000)):
        assert events == ["pipeline inicia", "respaldo inicia"]
    assert events[2:] == ["pipeline se detiene", "respaldo al cerrar"]


def test_closing_the_app_makes_the_real_shutdown_copy_within_the_limit(env, tmp_path):
    from fastapi.testclient import TestClient

    from backend.api.app import create_app

    respaldo.run_backup("inicio", now=NOW, **env)
    changed(env)
    dist = tmp_path / "dist"
    dist.mkdir()
    backup = respaldo.PeriodicBackup(interval=3600, remote_root=False, **env)
    app = create_app(FakePipeline(), db_path=env["db_path"], dist_dir=dist, seed_path=env["seed_path"], backup=backup)
    with TestClient(app, client=("127.0.0.1", 50000)):
        pass
    copies = names(env["local_root"] / "periodica")
    assert len(copies) == 1
    respaldo.check_copy(env["local_root"] / "periodica" / copies[0])
