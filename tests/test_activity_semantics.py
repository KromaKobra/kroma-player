import pytest
from app.activity.semantics import PlayMeter, classify, local_day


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
