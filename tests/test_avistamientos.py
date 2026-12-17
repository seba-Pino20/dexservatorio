import logging
import re
import sqlite3
from datetime import datetime, timedelta, timezone

import pytest

from backend.db.avistamientos import SightingRecorder
from backend.db.connection import connect, create_tables
from backend.db.semilla import load_species
from backend.inferencia.seguimiento import Track
from config import settings

SWAN = "cisne_de_cuello_negro"
COOT = "tagua_comun"
WINDOW = settings.SIGHTING_WINDOW_SECONDS
START = datetime(2026, 11, 6, 15, 0, 0, tzinfo=timezone.utc)


class FakeNow:
    def __init__(self, moment=START):
        self.moment = moment

    def __call__(self):
        return self.moment

    def advance(self, seconds):
        self.moment += timedelta(seconds=seconds)


def bird(code=SWAN, confidence=0.85, visible=True):
    return Track(1, (0, 0, 10, 10), 0.0, 0.0, code, confidence, visible=visible, codigo_clase=code,
                 confidence=confidence)


@pytest.fixture
def db(conn):
    load_species(conn, settings.SEED_PATH)
    return conn


def make(db, moment=START):
    clock = FakeNow(moment)
    return SightingRecorder(db, clock=clock), clock


def rows(db):
    return db.execute(
        "SELECT e.codigo_clase, a.porcentaje_conf, a.fecha_hora FROM avistamiento_log a "
        "JOIN especie e ON e.id_especie = a.id_especie ORDER BY a.id_avistamiento"
    ).fetchall()


def test_first_sighting_is_saved_in_utc_with_confidence_from_0_to_1(db):
    recorder, _ = make(db)
    assert recorder.record([bird(SWAN, 0.85)]) == [SWAN]
    [row] = rows(db)
    assert row["codigo_clase"] == SWAN
    assert row["porcentaje_conf"] == 0.85
    assert row["fecha_hora"] == "2026-11-06 15:00:00"
    assert re.fullmatch(r"\d{4}-\d{2}-\d{2} \d{2}:\d{2}:\d{2}", row["fecha_hora"])


def test_window_is_fixed_from_the_last_saved_sighting(db):
    recorder, clock = make(db)
    saved = []
    for second in (0, 60, WINDOW - 1, WINDOW, WINDOW + 1, 2 * WINDOW - 1, 2 * WINDOW):
        clock.moment = START + timedelta(seconds=second)
        if recorder.record([bird()]):
            saved.append(second)
    assert saved == [0, WINDOW, 2 * WINDOW]
    assert len(rows(db)) == 3


def test_window_is_counted_in_whole_seconds(db):
    recorder, clock = make(db, START.replace(microsecond=900000))
    assert recorder.record([bird()])
    clock.moment = START + timedelta(seconds=WINDOW - 1, microseconds=950000)
    assert recorder.record([bird()]) == []
    clock.moment = START + timedelta(seconds=WINDOW, microseconds=100000)
    assert recorder.record([bird()]) == [SWAN]


def test_species_have_their_own_window(db):
    recorder, clock = make(db)
    assert recorder.record([bird(SWAN)]) == [SWAN]
    clock.advance(100)
    assert recorder.record([bird(SWAN), bird(COOT)]) == [COOT]
    assert [row["codigo_clase"] for row in rows(db)] == [SWAN, COOT]


def test_window_survives_a_restart(db):
    first, clock = make(db)
    first.record([bird()])
    clock.advance(120)
    restarted = SightingRecorder(db, clock=clock)
    assert restarted.record([bird()]) == []
    clock.advance(WINDOW)
    assert restarted.record([bird()]) == [SWAN]
    assert len(rows(db)) == 2


def test_a_held_species_that_is_not_visible_is_not_saved(db):
    recorder, _ = make(db)
    assert recorder.record([bird(visible=False)]) == []
    assert recorder.record([bird(visible=True)]) == [SWAN]


def test_confidence_below_threshold_is_not_saved(db):
    recorder, _ = make(db)
    assert recorder.record([bird(confidence=0.69)]) == []
    assert recorder.record([bird(confidence=settings.CONFIDENCE_THRESHOLD)]) == [SWAN]


def test_species_missing_from_the_table_is_ignored_with_one_warning(db, caplog):
    recorder, _ = make(db)
    with caplog.at_level(logging.WARNING):
        assert recorder.record([bird("ave_desconocida")]) == []
        assert recorder.record([bird("ave_desconocida")]) == []
    assert caplog.text.count("ave_desconocida") == 1
    assert rows(db) == []


def test_time_is_converted_to_utc(db):
    chile = timezone(timedelta(hours=-3))
    recorder, _ = make(db, datetime(2026, 11, 6, 15, 0, 0, tzinfo=chile))
    recorder.record([bird()])
    assert rows(db)[0]["fecha_hora"] == "2026-11-06 18:00:00"


def test_time_without_timezone_is_rejected(db):
    recorder, _ = make(db, datetime(2026, 11, 6, 15, 0, 0))
    with pytest.raises(ValueError):
        recorder.record([bird()])
    assert rows(db) == []


def test_confidence_above_one_is_rejected_by_the_database_and_nothing_is_saved(db):
    recorder, _ = make(db)
    with pytest.raises(sqlite3.IntegrityError):
        recorder.record([bird(confidence=1.5)])
    assert rows(db) == []
    assert recorder.record([bird(confidence=0.9)]) == [SWAN]


def test_recorder_works_with_a_new_connection_to_the_same_file(tmp_path):
    path = tmp_path / "avistamientos.db"
    first = connect(path)
    create_tables(first)
    load_species(first, settings.SEED_PATH)
    clock = FakeNow()
    SightingRecorder(first, clock=clock).record([bird()])
    first.close()
    second = connect(path)
    clock.advance(10)
    assert SightingRecorder(second, clock=clock).record([bird()]) == []
    second.close()
