"""`TrackListModel.change_ids()`: what a shelf on Home does while somebody is looking at it."""
import random

import pytest
from PySide6.QtCore import QPersistentModelIndex
from PySide6.QtTest import QAbstractItemModelTester, QSignalSpy

from app.library.list_model import TrackListModel
from app.library.row_cache import TrackRowCache


class NoRows:
    def fetch_rows(self, ids, keys):
        return {}


@pytest.fixture
def model(qt_app):
    model = TrackListModel(TrackRowCache(NoRows()))
    model.tester = QAbstractItemModelTester(model, QAbstractItemModelTester.FailureReportingMode.Fatal)
    model.set_ids([1, 2, 3, 4, 5])
    return model


@pytest.mark.parametrize('ids', [[1, 2, 4, 5], [1, 3, 5, 6, 7], [1, 9, 2, 3, 4, 5], [1], [1, 2, 3, 4, 5]])
def test_the_songs_that_stay_keep_their_rows(model, ids):
    rows = {i: QPersistentModelIndex(model.index(n)) for n, i in enumerate(model.track_ids())}
    resets, counts = QSignalSpy(model.modelReset), QSignalSpy(model.countChanged)
    model.change_ids(ids)
    assert model.track_ids() == ids and model.rowCount() == len(ids) and resets.count() == 0
    assert all(rows[i].isValid() == (i in ids) and (i not in ids or rows[i].row() == ids.index(i)) for i in rows)
    assert (counts.count() > 0) == (ids != [1, 2, 3, 4, 5])


@pytest.mark.parametrize('ids', [[], [6, 7], [2, 1, 3], [9, 1, 2, 3, 4, 5]])
def test_another_list_or_a_new_first_song_starts_from_the_beginning(model, ids):
    resets = QSignalSpy(model.modelReset)
    model.change_ids(ids)
    assert model.track_ids() == ids and resets.count() == 1


def test_any_change_ends_in_what_was_asked_for(model):
    rng = random.Random(4)
    for _ in range(300):
        model.change_ids(rng.sample(range(12), rng.randrange(9)))
        ids = rng.sample(range(12), rng.randrange(9))
        model.change_ids(ids)
        assert model.track_ids() == ids and model.selectedTrackIds() == []
