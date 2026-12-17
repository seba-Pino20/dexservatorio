import logging
import os
import sqlite3
import subprocess
import sys
import threading
import time
from datetime import datetime, timezone
from types import SimpleNamespace

import pytest

from backend.db.avistamientos import SightingRecorder
from backend.db.connection import connect, create_tables
from backend.db.estadisticas import connect_read_only, summarize
from backend.db.semilla import load_species
from backend.inferencia.pipeline import Pipeline
from backend.inferencia.seguimiento import Tracker
from config import settings

NOW = datetime(2027, 1, 1, 12, 0, 0, tzinfo=timezone.utc)
BIRD = SimpleNamespace(visible=True, confidence=0.9, codigo_clase="queltehue")


@pytest.fixture
def db_path(tmp_path):
    path = tmp_path / "base.db"
    conn = connect(path)
    create_tables(conn)
    load_species(conn, settings.SEED_PATH)
    conn.close()
    return path


def rows(path):
    conn = sqlite3.connect(path)
    try:
        return conn.execute("SELECT COUNT(*) FROM avistamiento_log").fetchone()[0]
    finally:
        conn.close()


def test_the_database_uses_wal_and_a_short_busy_timeout(db_path):
    conn = connect(db_path)
    try:
        assert conn.execute("PRAGMA journal_mode").fetchone()[0] == "wal"
        assert conn.execute("PRAGMA busy_timeout").fetchone()[0] == int(settings.DB_BUSY_TIMEOUT_SECONDS * 1000)
    finally:
        conn.close()


def test_an_open_read_does_not_freeze_the_recorder_nor_duplicate(db_path):
    # el caso de la auditoria, la pagina de estadisticas leyendo justo cuando se registra un ave
    # con filas, asi la lectura queda a medias y mantiene su bloqueo
    old = connect(db_path)
    old.executemany("INSERT INTO avistamiento_log (id_especie, porcentaje_conf, fecha_hora) VALUES (1, 0.9, ?)",
                    [("2026-01-0%d 10:00:00" % day,) for day in range(1, 6)])
    old.commit()
    old.close()
    reader = connect_read_only(db_path)
    cursor = reader.execute("SELECT * FROM avistamiento_log")
    cursor.fetchone()
    recorder = SightingRecorder(connect(db_path), clock=lambda: NOW)
    try:
        started = time.monotonic()
        assert recorder.record([BIRD]) == ["queltehue"]
        assert time.monotonic() - started < 1.0
        assert recorder.record([BIRD]) == []
    finally:
        cursor.close()
        reader.close()
        recorder.close()
    assert rows(db_path) == 6


def test_a_failed_commit_is_rolled_back_and_never_saved_twice(db_path):
    # otra conexion tiene la escritura tomada, el registro falla rapido y no deja la insercion pendiente
    blocker = sqlite3.connect(db_path, timeout=0)
    blocker.execute("BEGIN IMMEDIATE")
    recorder = SightingRecorder(connect(db_path), clock=lambda: NOW)
    try:
        started = time.monotonic()
        with pytest.raises(sqlite3.OperationalError):
            recorder.record([BIRD])
        assert time.monotonic() - started < 1.5
        blocker.rollback()
        assert recorder.record([BIRD]) == ["queltehue"]
        assert recorder.record([BIRD]) == []
    finally:
        blocker.close()
        recorder.close()
    assert rows(db_path) == 1


def test_the_statistics_page_reads_a_wal_database_read_only(db_path):
    recorder = SightingRecorder(connect(db_path), clock=lambda: NOW)
    recorder.record([BIRD])
    # con el registrador abierto, como en la demostracion
    conn = connect_read_only(db_path)
    try:
        assert summarize(conn)["total"] == 1
        with pytest.raises(sqlite3.OperationalError):
            conn.execute("DELETE FROM avistamiento_log")
    finally:
        conn.close()
    recorder.close()
    # y sin ninguna otra conexion abierta
    conn = connect_read_only(db_path)
    try:
        assert summarize(conn)["total"] == 1
    finally:
        conn.close()


def wal_files(path):
    return [name for name in (path.name + "-wal", path.name + "-shm") if (path.parent / name).exists()]


def test_the_last_writing_connection_removes_the_wal_files(db_path):
    recorder = SightingRecorder(connect(db_path), clock=lambda: NOW)
    recorder.record([BIRD])
    assert wal_files(db_path)
    recorder.close()
    assert wal_files(db_path) == []
    # una lectura de solo lectura deja -wal y -shm vacios, no los puede borrar, la siguiente de escritura los quita
    conn = connect_read_only(db_path)
    summarize(conn)
    conn.close()
    connect(db_path).close()
    assert wal_files(db_path) == []
    assert rows(db_path) == 1


def test_the_clean_database_made_from_the_seed_has_no_wal_files(tmp_path):
    base = tmp_path / "limpia.db"
    env = {**os.environ, settings.DB_PATH_ENV: str(base)}
    result = subprocess.run([sys.executable, "-m", "scripts.cargar_semilla"], cwd=settings.BASE_DIR, env=env,
                            capture_output=True, text=True, timeout=120)
    assert result.returncode == 0, result.stderr
    assert wal_files(base) == []
    assert rows(base) == 0


class FakeGrabber:
    status = "ok"

    def __init__(self):
        self.frame_id = 0

    def latest(self):
        import numpy as np

        self.frame_id += 1
        return self.frame_id, np.zeros((48, 64, 3), dtype=np.uint8)


class NoDetections:
    def detect(self, frame):
        return []


def test_a_failing_recorder_is_closed_and_opened_again_and_logged_slowly(caplog):
    made, closed = [], []

    class Recorder:
        def __init__(self):
            made.append(self)

        def record(self, birds):
            raise sqlite3.OperationalError("disk I/O error")

        def close(self):
            closed.append(self)

    clock = SimpleNamespace(now=100.0)
    pipe = Pipeline(FakeGrabber(), NoDetections(), Tracker(), Recorder, {}, threading.Event(), clock=lambda: clock.now)
    with caplog.at_level(logging.ERROR):
        for _ in range(5):
            clock.now += 0.1
            pipe.process_once()
    assert len(made) == 5 and closed == made
    assert caplog.text.count("No se pudo registrar el avistamiento") == 1
