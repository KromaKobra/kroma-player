import itertools

import pytest
from app.activity import semantics
from app.activity.schema import open_database
from app.activity.semantics import END_REASONS, INTENTS, START_REASONS, PlayMeter, classify, local_day


@pytest.mark.parametrize('duration,listened,furthest,reason,outcome,skip', [
    (180000, 29999, 179000, 'finished', 'partial', 0),
    (180000, 30000, 30000, 'next', 'play', 0),
    (180000, 5000, 5000, 'next', 'partial', 1),
    (180000, 5000, 5000, 'replaced', 'partial', 0),
    (180000, 162000, 162000, 'finished', 'completed', 0),
    (180000, 180000, 20000, 'finished', 'play', 0),
    (8000, 4000, 4000, 'next', 'play', 0),
    (8000, 6000, 6000, 'finished', 'completed', 0),
    (0, 30000, 30000, 'stopped', 'play', 0),
    (0, 29999, 29999, 'next', 'partial', 1),
])
def test_classification(duration, listened, furthest, reason, outcome, skip):
    result = classify(listened, duration, furthest, reason)
    assert result['outcome'] == outcome
    assert result['skipped'] == skip


def test_meter_discontinuities():
    meter = PlayMeter()
    for n in range(1, 41):
        meter.tick(n / 4, n / 4)
    assert meter.listened == 10
    meter.reset(100, 10)  # seek forward
    meter.tick(100.25, 10.25)
    meter.tick(100.25, 500)  # stall or sleep
    meter.tick(100.5, 500.25, volume=0)
    meter.tick(100.75, 500.5, playing=False)
    meter.reset(0, 600)  # backwards seek / resume
    meter.tick(.25, 600.25)
    meter.tick(160, 600.5)  # unannounced jump
    assert meter.listened == 10.5
    assert meter.furthest == 100.25


def test_day_has_frozen_offset():
    day, offset = local_day(1730611800000)
    assert len(str(day)) == 8
    assert -720 <= offset <= 840


@pytest.fixture
def describe(tmp_path):
    """Which of some rules from semantics.py hold for a play with these values."""
    conn = open_database(tmp_path / 'activity.db')
    def holds(rules, **play):
        play = dict(dict(play_key='one', item_id=1, started_at=0, ended_at=0, local_day=0, utc_offset_min=0,
                         listened_ms=0, duration_ms=0, furthest_ms=0, start_reason='auto', end_reason='finished',
                         intent='context', outcome='', counted=0, completed=0, skipped=0, finalized=1), **play)
        conn.execute('PRAGMA foreign_keys=OFF')
        conn.execute('DELETE FROM plays')
        conn.execute(f"INSERT INTO plays({','.join(play)}) VALUES({','.join('?' for _ in play)})", tuple(play.values()))
        return [rule for rule in rules
                if conn.execute(f'SELECT {getattr(semantics, rule)} FROM plays').fetchone()[0]]
    yield holds
    conn.close()


@pytest.mark.parametrize('intent,start_reason,kind', [
    ('direct', 'selected', 'PICKED'), ('direct', 'restart', 'PICKED'), ('direct', 'previous', 'PICKED'),
    # The second of twenty selected songs. Nobody chose that moment to hear it.
    ('direct', 'auto', 'QUEUED'), ('direct', 'next', 'QUEUED'), ('direct', 'resume', 'QUEUED'),
    ('queued', 'auto', 'QUEUED'), ('queued', 'next', 'QUEUED'),
    ('context', 'selected', 'CAME_WITH'), ('context', 'auto', 'CAME_WITH'),
])
def test_how_a_play_began(describe, intent, start_reason, kind):
    assert describe(('PICKED', 'QUEUED', 'CAME_WITH'), intent=intent, start_reason=start_reason) == [kind]


def test_every_play_began_in_exactly_one_way(describe):
    for intent, start_reason in itertools.product(INTENTS, START_REASONS):
        assert len(describe(('PICKED', 'QUEUED', 'CAME_WITH'), intent=intent, start_reason=start_reason)) == 1


@pytest.mark.parametrize('listened,end_reason,kind', [
    (5000, 'next', ['SKIPPED_EARLY']), (90000, 'next', ['LEFT_PARTWAY']), (180000, 'next', []),
    (180000, 'finished', []),
])
def test_how_a_play_was_left(describe, listened, end_reason, kind):
    result = classify(listened, 180000, listened, end_reason)
    assert describe(('SKIPPED_EARLY', 'LEFT_PARTWAY'), end_reason=end_reason, **result) == kind


def test_only_next_says_a_song_was_left(describe):
    for end_reason in END_REASONS - {'next'}:
        for listened in (5000, 90000):
            result = classify(listened, 180000, listened, end_reason)
            assert describe(('SKIPPED_EARLY', 'LEFT_PARTWAY'), end_reason=end_reason, **result) == []
