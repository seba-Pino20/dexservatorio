import pytest

from backend.inferencia.detector import Detection
from backend.inferencia.seguimiento import ANALYZING, CONFIRMED, LOSING, Tracker, iou, one_per_species
from config import settings

SWAN = "cisne_de_cuello_negro"
COOT = "tagua_comun"
LAPWING = "queltehue"
BOX = (100, 100, 200, 180)


def det(code=SWAN, confidence=0.9, box=BOX):
    return Detection(code, confidence, box)


def run(tracker, start, seconds, make, fps=30):
    # Pasa cuadros de un video simulado. make(t) devuelve la lista de detecciones de ese momento
    step = 1 / fps
    count = round(seconds * fps)
    tracks = []
    for k in range(count):
        t = start + k * step
        tracks = tracker.update(make(t), t)
    return start + count * step, tracks


def test_defaults_come_from_settings():
    tracker = Tracker()
    assert tracker._confirm_seconds == settings.TRACK_CONFIRM_SECONDS == 2.0
    assert tracker._gap_seconds == settings.TRACK_GAP_SECONDS == 0.3
    assert tracker._hold_seconds == settings.DETECTION_HOLD_SECONDS
    assert tracker._dominance == settings.TRACK_SPECIES_DOMINANCE


def test_iou_of_known_boxes():
    assert iou((0, 0, 10, 10), (0, 0, 10, 10)) == 1.0
    assert iou((0, 0, 10, 10), (20, 20, 30, 30)) == 0.0
    assert iou((0, 0, 10, 10), (5, 0, 15, 10)) == pytest.approx(1 / 3)


# --- confirmación por tiempo ---

def test_a_bird_seen_for_less_than_two_seconds_is_not_confirmed():
    tracker = Tracker()
    _, tracks = run(tracker, 0.0, 1.9, lambda t: [det()])
    assert [track.state for track in tracks] == [ANALYZING]
    assert tracker.confirmed() == []


def test_a_bird_seen_for_two_seconds_is_confirmed_by_the_clock():
    tracker = Tracker()
    _, tracks = run(tracker, 0.0, 2.1, lambda t: [det()])
    assert len(tracks) == 1
    track = tracks[0]
    assert track.state == CONFIRMED and track.codigo_clase == SWAN
    assert 2.0 <= track.since <= 2.05
    assert tracker.confirmed() == [track]


@pytest.mark.parametrize("fps", [5, 15, 30, 60])
def test_confirmation_depends_on_time_and_not_on_the_number_of_frames(fps):
    tracker = Tracker()
    run(tracker, 0.0, 1.8, lambda t: [det()], fps=fps)
    assert tracker.confirmed() == []
    _, tracks = run(tracker, 1.8, 0.5, lambda t: [det()], fps=fps)
    assert tracks[0].state == CONFIRMED
    assert tracks[0].since == pytest.approx(2.0, abs=1 / fps + 1e-6)


def test_a_track_that_disappears_before_two_seconds_leaves_no_trace():
    tracker = Tracker()
    end, _ = run(tracker, 0.0, 1.5, lambda t: [det()])
    tracks = tracker.update([], end + settings.TRACK_GAP_SECONDS + 0.1)
    assert tracks == [] and tracker.confirmed() == []


def test_a_hole_shorter_than_the_tolerance_does_not_break_the_track():
    tracker = Tracker()
    run(tracker, 0.0, 1.0, lambda t: [det()])
    # 0,2 s sin detección
    run(tracker, 1.2, 1.3, lambda t: [det()])
    tracks = tracker.tracks()
    assert len(tracks) == 1 and tracks[0].id == 1 and tracks[0].state == CONFIRMED


def test_a_hole_longer_than_the_tolerance_starts_a_new_track():
    tracker = Tracker()
    run(tracker, 0.0, 1.0, lambda t: [det()])
    tracker.update([], 1.2)
    tracker.update([], 1.4)  # pasó más de 0,3 s desde la última vez que se vio
    assert tracker.tracks() == []
    run(tracker, 1.5, 1.0, lambda t: [det()])
    track = tracker.tracks()[0]
    assert track.id == 2 and track.first_seen == pytest.approx(1.5) and track.state == ANALYZING


# --- seguimiento por posición, no por nombre ---

def test_the_same_bird_that_alternates_names_stays_one_track():
    tracker = Tracker()
    codes = [COOT, LAPWING]
    frame = {"n": 0}

    def make(t):
        frame["n"] += 1
        return [det(codes[frame["n"] % 2], box=(100 + frame["n"], 100, 200 + frame["n"], 180))]

    run(tracker, 0.0, 2.5, make)
    assert len(tracker.tracks()) == 1
    assert tracker.tracks()[0].id == 1


def test_names_without_a_dominant_species_are_not_confirmed():
    tracker = Tracker()
    frame = {"n": 0}

    def make(t):
        frame["n"] += 1
        return [det(COOT if frame["n"] % 2 else LAPWING)]

    run(tracker, 0.0, 4.0, make)
    assert tracker.confirmed() == []
    assert tracker.tracks()[0].state == ANALYZING


def test_the_dominant_species_wins_when_it_has_enough_of_the_frames():
    tracker = Tracker(dominance=0.7)
    frame = {"n": 0}

    def make(t):
        frame["n"] += 1
        # 8 de cada 10 cuadros con un nombre y 2 con otro
        return [det(LAPWING if frame["n"] % 10 in (3, 7) else COOT)]

    run(tracker, 0.0, 2.2, make)
    assert [track.codigo_clase for track in tracker.confirmed()] == [COOT]


def test_a_species_below_the_dominance_is_not_confirmed():
    tracker = Tracker(dominance=0.7)
    frame = {"n": 0}

    def make(t):
        frame["n"] += 1
        return [det(LAPWING if frame["n"] % 10 in (1, 2, 3, 4) else COOT)]  # 60% y 40%

    run(tracker, 0.0, 2.2, make)
    assert tracker.confirmed() == []


def test_an_ambiguous_start_can_still_be_confirmed_later_with_a_dominant_species():
    tracker = Tracker(dominance=0.7)
    frame = {"n": 0}

    def make(t):
        frame["n"] += 1
        if t < 2.0:
            return [det(COOT if frame["n"] % 2 else LAPWING)]
        return [det(COOT)]

    run(tracker, 0.0, 2.2, make)
    assert tracker.confirmed() == []
    run(tracker, 2.2, 1.5, lambda t: [det(COOT)])
    assert [track.codigo_clase for track in tracker.confirmed()] == [COOT]


def test_the_stored_confidence_is_the_average_of_the_winner_frames_only():
    tracker = Tracker(dominance=0.7)
    frame = {"n": 0}

    def make(t):
        frame["n"] += 1
        if frame["n"] % 5 == 0:
            return [det(LAPWING, 0.71)]  # 20% de otro nombre, no entra al promedio
        return [det(COOT, 0.90 if frame["n"] % 2 else 0.80)]

    run(tracker, 0.0, 2.5, make)
    track = tracker.confirmed()[0]
    assert track.codigo_clase == COOT
    count, total = track.totals[COOT]
    assert track.confidence == pytest.approx(total / count)
    assert 0.80 < track.confidence < 0.90
    assert track.confidence >= settings.CONFIDENCE_THRESHOLD


def test_the_average_covers_the_whole_track_and_not_only_the_last_window():
    tracker = Tracker()
    run(tracker, 0.0, 2.1, lambda t: [det(confidence=0.80)])
    run(tracker, 2.1, 3.0, lambda t: [det(confidence=0.95)])
    track = tracker.confirmed()[0]
    assert 0.80 < track.confidence < 0.95
    assert track.frame_confidence == 0.95


# --- varias aves y asociación ---

def test_two_birds_far_apart_are_two_independent_tracks():
    tracker = Tracker()
    far = (600, 300, 700, 380)
    run(tracker, 0.0, 2.2, lambda t: [det(SWAN), det(COOT, box=far)])
    assert sorted(track.codigo_clase for track in tracker.confirmed()) == sorted([COOT, SWAN])


def test_a_second_bird_that_appears_later_has_its_own_clock():
    tracker = Tracker()
    far = (600, 300, 700, 380)
    run(tracker, 0.0, 2.2, lambda t: [det(SWAN)])
    run(tracker, 2.2, 1.0, lambda t: [det(SWAN), det(COOT, box=far)])
    states = {track.last_class: track.state for track in tracker.tracks()}
    assert states == {SWAN: CONFIRMED, COOT: ANALYZING}


def test_confirmed_birds_are_listed_in_the_order_they_were_confirmed():
    tracker = Tracker()
    far = (600, 300, 700, 380)
    run(tracker, 0.0, 1.0, lambda t: [det(COOT, box=far)])
    run(tracker, 1.0, 1.5, lambda t: [det(COOT, box=far), det(SWAN)])
    run(tracker, 2.5, 2.0, lambda t: [det(COOT, box=far), det(SWAN)])
    assert [track.codigo_clase for track in tracker.confirmed()] == [COOT, SWAN]


def test_a_different_species_that_only_partly_overlaps_is_not_taken_as_the_same_bird():
    tracker = Tracker()
    run(tracker, 0.0, 1.0, lambda t: [det(SWAN, box=(100, 100, 200, 180))])
    # IoU de 1/3 con otro nombre: no alcanza para quitarle la pista al ave de antes
    other = det(COOT, box=(150, 100, 250, 180))
    tracker.update([det(SWAN, box=(100, 100, 200, 180)), other], 1.05)
    assert len(tracker.tracks()) == 2


def test_the_same_species_that_overlaps_enough_keeps_the_track():
    tracker = Tracker()
    run(tracker, 0.0, 1.0, lambda t: [det(SWAN, box=(100, 100, 200, 180))])
    tracker.update([det(SWAN, box=(120, 100, 220, 180))], 1.05)
    assert len(tracker.tracks()) == 1


def test_a_bird_that_moves_steadily_is_followed():
    tracker = Tracker()

    def make(t):
        x = 100 + 60 * t  # 60 píxeles por segundo
        return [det(box=(x, 100, x + 100, 180))]

    run(tracker, 0.0, 3.0, make)
    assert len(tracker.tracks()) == 1 and tracker.tracks()[0].state == CONFIRMED


def test_a_jump_without_overlap_is_followed_by_center_distance_with_the_same_name():
    tracker = Tracker()
    run(tracker, 0.0, 1.0, lambda t: [det(SWAN, box=(100, 100, 200, 180))])
    # IoU de 0,25 (menos que el mínimo) pero con los centros a 60 px, dentro del alcance
    tracker.update([det(SWAN, box=(160, 100, 260, 180))], 1.05)
    assert len(tracker.tracks()) == 1


def test_a_jump_with_low_overlap_and_another_name_is_a_new_bird():
    tracker = Tracker()
    run(tracker, 0.0, 1.0, lambda t: [det(SWAN, box=(100, 100, 200, 180))])
    tracker.update([det(COOT, box=(160, 100, 260, 180))], 1.05)
    assert len(tracker.tracks()) == 2


def test_a_far_detection_is_not_taken_by_the_center_distance_fallback():
    tracker = Tracker()
    run(tracker, 0.0, 1.0, lambda t: [det(SWAN, box=(100, 100, 200, 180))])
    tracker.update([det(SWAN, box=(700, 400, 800, 480))], 1.05)
    assert len(tracker.tracks()) == 2


def test_each_detection_goes_to_one_track_only():
    tracker = Tracker()
    run(tracker, 0.0, 1.0, lambda t: [det(SWAN, box=(100, 100, 200, 180)), det(SWAN, box=(130, 100, 230, 180))])
    assert len(tracker.tracks()) == 2
    tracker.update([det(SWAN, box=(105, 100, 205, 180))], 1.05)
    visible = [track for track in tracker.tracks() if track.visible]
    assert len(visible) == 1


# --- pista confirmada que se pierde ---

def test_a_confirmed_track_that_is_lost_is_kept_for_the_hold_time():
    tracker = Tracker()
    end, _ = run(tracker, 0.0, 2.5, lambda t: [det()])
    tracks = tracker.update([], end + 0.5)
    assert len(tracks) == 1 and tracks[0].state == LOSING and tracks[0].visible is False
    assert tracker.confirmed() == tracks


def test_a_confirmed_track_is_removed_after_the_hold_time():
    tracker = Tracker()
    end, _ = run(tracker, 0.0, 2.5, lambda t: [det()])
    last = end - 1 / 30
    tracker.update([], last + settings.DETECTION_HOLD_SECONDS - 0.05)
    assert len(tracker.confirmed()) == 1
    tracker.update([], last + settings.DETECTION_HOLD_SECONDS + 0.05)
    assert tracker.tracks() == []


def test_a_lost_track_that_comes_back_keeps_its_identity_and_state():
    tracker = Tracker()
    end, _ = run(tracker, 0.0, 2.5, lambda t: [det()])
    tracker.update([], end + 0.4)
    tracks = tracker.update([det()], end + 0.8)
    assert len(tracks) == 1 and tracks[0].id == 1
    assert tracks[0].state == CONFIRMED and tracks[0].visible is True


def test_the_species_of_a_confirmed_track_does_not_change_when_the_name_changes_later():
    tracker = Tracker()
    run(tracker, 0.0, 2.5, lambda t: [det(COOT)])
    run(tracker, 2.5, 3.0, lambda t: [det(LAPWING)])
    track = tracker.confirmed()[0]
    assert track.codigo_clase == COOT


def test_the_thumbnail_fields_survive_between_frames():
    tracker = Tracker()
    run(tracker, 0.0, 2.5, lambda t: [det()])
    track = tracker.confirmed()[0]
    track.thumbnail = b"jpeg"
    track.thumbnail_confidence = 0.9
    run(tracker, 2.5, 0.5, lambda t: [det()])
    assert tracker.confirmed()[0].thumbnail == b"jpeg"


def test_empty_input_gives_an_empty_list():
    assert Tracker().update([], 0.0) == []


def test_a_bird_that_returns_after_a_long_silence_is_a_new_track_even_in_the_same_place():
    tracker = Tracker()
    run(tracker, 0.0, 1.0, lambda t: [det()])
    # Sin cuadros durante 5 s (por ejemplo, una caída del video): el recuadro igual no cuenta como la misma pista
    tracks = tracker.update([det()], 6.0)
    assert len(tracks) == 1 and tracks[0].id == 2 and tracks[0].first_seen == 6.0


def test_a_confirmed_bird_that_returns_after_the_hold_time_has_to_be_confirmed_again():
    tracker = Tracker()
    end, _ = run(tracker, 0.0, 2.5, lambda t: [det()])
    tracks = tracker.update([det()], end + 10.0)
    assert len(tracks) == 1 and tracks[0].id == 2 and tracks[0].state == ANALYZING
    assert tracker.confirmed() == []


# --- una entrada por especie ---

def confirmed_track(tracker, code, box, start=0.0):
    run(tracker, start, 2.5, lambda t: [det(code, box=box)])


def test_one_per_species_keeps_a_single_bird_for_each_species():
    tracker = Tracker()
    run(tracker, 0.0, 2.5, lambda t: [det(SWAN, box=(100, 100, 200, 180)), det(SWAN, box=(400, 100, 500, 180)),
                                      det(COOT, box=(700, 300, 800, 380))])
    assert len(tracker.confirmed()) == 3
    chosen = one_per_species(tracker.confirmed())
    assert sorted(track.codigo_clase for track in chosen) == sorted([SWAN, COOT])


def test_one_per_species_prefers_the_one_that_is_visible_and_then_the_oldest():
    tracker = Tracker()
    first, second = (100, 100, 200, 180), (400, 100, 500, 180)
    run(tracker, 0.0, 2.5, lambda t: [det(SWAN, box=first)])
    run(tracker, 2.5, 2.5, lambda t: [det(SWAN, box=first), det(SWAN, box=second)])
    run(tracker, 5.0, 0.5, lambda t: [det(SWAN, box=first), det(SWAN, box=second)])
    chosen = one_per_species(tracker.confirmed())
    assert len(chosen) == 1 and chosen[0].bbox == first
    # Si la más antigua deja de verse, se queda la que sí se ve
    run(tracker, 5.5, 0.5, lambda t: [det(SWAN, box=second)])
    chosen = one_per_species(tracker.confirmed())
    assert len(chosen) == 1 and chosen[0].bbox == second and chosen[0].visible


def test_one_per_species_keeps_the_order_of_the_first_confirmation_of_each_species():
    tracker = Tracker()
    swan_box, coot_box = (100, 100, 200, 180), (700, 300, 800, 380)
    run(tracker, 0.0, 2.5, lambda t: [det(COOT, box=coot_box)])
    run(tracker, 2.5, 2.5, lambda t: [det(COOT, box=coot_box), det(SWAN, box=swan_box)])
    assert [track.codigo_clase for track in one_per_species(tracker.confirmed())] == [COOT, SWAN]


def test_one_per_species_of_nothing_is_empty():
    assert one_per_species([]) == []
