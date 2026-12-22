import json
import shutil
import sqlite3
from datetime import datetime, timedelta

import pytest

from backend import respaldo
from backend.db.connection import connect, create_tables
from backend.db.semilla import export_species, load_species
from config import settings
from scripts import restaurar_respaldo as restore

NOW = datetime(2026, 12, 18, 10, 0, 0)
SWAN = "cisne_de_cuello_negro"
EDITED = "Descripcion editada antes del respaldo."


@pytest.fixture
def env(tmp_path, monkeypatch):
    # base, semilla y respaldos de prueba, la base y la semilla reales no se tocan
    data = tmp_path / "data"
    data.mkdir()
    seed = data / "semilla_especies.json"
    shutil.copy2(settings.SEED_PATH, seed)
    db = data / "dexservatorio.db"
    conn = connect(db)
    create_tables(conn)
    load_species(conn, seed)
    for hour in range(3):
        conn.execute("INSERT INTO avistamiento_log (id_especie, porcentaje_conf, fecha_hora) "
                     "VALUES (1, 0.9, ?)", (f"2026-12-17 1{hour}:00:00",))
    conn.execute("UPDATE especie SET descripcion = ? WHERE codigo_clase = ?", (EDITED, SWAN))
    conn.commit()
    # como el panel /admin, la semilla se reescribe desde la base
    export_species(conn, seed)
    conn.close()
    monkeypatch.setattr(settings, "DB_PATH", db)
    monkeypatch.setattr(settings, "SEED_PATH", seed)
    monkeypatch.setattr(settings, "BACKUP_DIR", tmp_path / "respaldos")
    monkeypatch.delenv(settings.BACKUP_NETWORK_ENV, raising=False)
    return {"db": db, "seed": seed, "local": tmp_path / "respaldos", "nas": tmp_path / "nas", "tmp": tmp_path}


def backup(env, kind="admin", now=NOW, remote=None):
    return respaldo.run_backup(kind, db_path=env["db"], seed_path=env["seed"], local_root=env["local"],
                               remote_root=remote, now=now)


def state(db):
    conn = sqlite3.connect(db)
    try:
        total = conn.execute("SELECT COUNT(*) FROM avistamiento_log").fetchone()[0]
        text = conn.execute("SELECT descripcion FROM especie WHERE codigo_clase = ?", (SWAN,)).fetchone()[0]
    finally:
        conn.close()
    return total, text


def lose_everything(env):
    # simula la perdida de la base y de la semilla del equipo
    for path in env["db"].parent.iterdir():
        path.unlink()


def run(argv, **options):
    lines = []
    code = restore.main(argv, running=lambda: False, out=lines.append, now=NOW + timedelta(hours=5), **options)
    return code, "\n".join(lines)


def test_restores_the_newest_local_copy_with_history_and_edited_sheet(env):
    backup(env, "inicio")
    backup(env, "admin", NOW + timedelta(minutes=1))
    lose_everything(env)
    code, text = run(["--si"])
    assert code == 0, text
    assert "local admin 20261218-100100" in text
    assert state(env["db"]) == (3, EDITED)
    assert json.loads(env["seed"].read_text(encoding="utf-8"))[0]["descripcion"] == EDITED
    assert not (env["local"] / restore.WORK_NAME).exists()


def test_restores_from_the_network_on_a_replacement_computer(env):
    backup(env, remote=env["nas"])
    lose_everything(env)
    shutil.rmtree(env["local"])
    code, text = run(["--si", "--origen", "red", "--red", str(env["nas"])])
    assert code == 0, text
    assert "red    admin" in text or "red admin" in text
    assert state(env["db"]) == (3, EDITED)


def test_the_network_variable_is_used_when_no_path_is_given(env, monkeypatch):
    backup(env, remote=env["nas"])
    shutil.rmtree(env["local"])
    monkeypatch.setenv(settings.BACKUP_NETWORK_ENV, str(env["nas"]))
    code, text = run(["--lista"])
    assert code == 0 and "red" in text and "1 copias" in text


def test_what_was_there_is_saved_before_restoring_with_its_wal(env):
    backup(env)
    conn = connect(env["db"])
    conn.execute("INSERT INTO avistamiento_log (id_especie, porcentaje_conf, fecha_hora) VALUES (2, 0.8, '2026-12-18 12:00:00')")
    conn.commit()
    # la conexion queda abierta para que el ultimo avistamiento siga en el -wal
    shutil.copy2(env["db"], env["tmp"] / "copia_base.db")
    wal = env["db"].with_name("dexservatorio.db-wal")
    assert wal.stat().st_size > 0
    wal_copy = env["tmp"] / "copia_wal"
    shutil.copy2(wal, wal_copy)
    conn.close()
    # se deja la base anterior tal como estaba con el programa cerrado de golpe, base mas -wal
    shutil.copy2(env["tmp"] / "copia_base.db", env["db"])
    shutil.copy2(wal_copy, wal)
    code, text = run(["--si"])
    assert code == 0, text
    saved = env["local"] / respaldo.BEFORE_RESTORE / "20261218-150000"
    assert {path.name for path in saved.iterdir()} >= {"dexservatorio.db", "dexservatorio.db-wal", "semilla_especies.json"}
    assert state(saved / "dexservatorio.db")[0] == 4
    assert state(env["db"]) == (3, EDITED)
    assert not wal.exists() or wal.stat().st_size == 0


def test_nothing_changes_while_the_program_runs(env):
    backup(env)
    lose_everything(env)
    lines = []
    assert restore.main(["--si"], running=lambda: True, out=lines.append) == 1
    assert "corriendo" in lines[0] and not env["db"].exists()


def test_nothing_changes_without_writing_si(env):
    backup(env)
    conn = connect(env["db"])
    conn.execute("DELETE FROM avistamiento_log")
    conn.commit()
    conn.close()
    code, text = run([], read=lambda prompt: "")
    assert code == 1 and "No se cambio nada" in text
    assert state(env["db"])[0] == 0
    assert not (env["local"] / respaldo.BEFORE_RESTORE).exists()


def test_a_damaged_newest_copy_is_skipped_for_the_previous_good_one(env):
    backup(env, now=NOW)
    good = state(env["db"])
    newest = backup(env, now=NOW + timedelta(minutes=1))["local"]
    (env["local"] / "admin" / newest / "dexservatorio.db").write_bytes(b"danada" * 1000)
    lose_everything(env)
    code, text = run(["--si"])
    assert code == 0, text
    assert f"Se salta local admin {newest}" in text and "20261218-100000" in text
    assert state(env["db"]) == good


def test_a_given_copy_folder_is_used(env):
    backup(env, now=NOW)
    backup(env, now=NOW + timedelta(minutes=1))
    lose_everything(env)
    code, text = run(["--si", "--copia", str(env["local"] / "admin" / "20261218-100000")])
    assert code == 0 and "indicada" in text and "20261218-100000" in text


def test_no_copies_means_no_change(env):
    code, text = run(["--si"])
    assert code == 1 and "No hay copias" in text


def test_the_restored_base_is_served_and_startup_does_not_reload_the_seed(env, tmp_path):
    # el arranque no vuelve a cargar la semilla, la ficha editada y el historial de la base restaurada quedan
    from fastapi.testclient import TestClient

    from backend.api.app import create_app
    from scripts import iniciar_servidor

    backup(env)
    lose_everything(env)
    assert run(["--si"])[0] == 0
    assert "load_species" not in vars(iniciar_servidor)

    class Pipeline:
        def start(self):
            pass

        def stop(self):
            pass

    dist = tmp_path / "dist"
    dist.mkdir()
    app = TestClient(create_app(Pipeline(), db_path=env["db"], dist_dir=dist, seed_path=env["seed"]),
                     client=("127.0.0.1", 50000), base_url="http://127.0.0.1:8000")
    sheets = {item["codigo_clase"]: item for item in app.get("/api/admin/especies").json()["especies"]}
    assert sheets[SWAN]["descripcion"] == EDITED
    assert state(env["db"]) == (3, EDITED)


def test_a_newer_periodic_copy_is_the_one_restored(env):
    backup(env, "inicio")
    conn = connect(env["db"])
    conn.execute("INSERT INTO avistamiento_log (id_especie, porcentaje_conf, fecha_hora) VALUES (3, 0.9, '2026-12-18 15:00:00')")
    conn.commit()
    conn.close()
    backup(env, "periodica", NOW + timedelta(hours=6))
    lose_everything(env)
    code, text = run(["--si"])
    assert code == 0 and "local periodica 20261218-160000" in text
    assert state(env["db"])[0] == 4
