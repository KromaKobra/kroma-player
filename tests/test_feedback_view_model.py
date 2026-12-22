"""The heart in the player bar, and what the menus say and do about favorites and *Suggest less*."""
from types import SimpleNamespace

import pytest
from PySide6.QtCore import QObject, Signal
from PySide6.QtTest import QSignalSpy
from sqlalchemy.exc import OperationalError

from app.viewmodels.feedback_view_model import FeedbackViewModel
from test_track_feedback import library  # noqa: F401


class Player(QObject):
    current_track_changed = Signal()
    current_track_id = -1

    def play(self, song):
        self.current_track_id = song
        self.current_track_changed.emit()


@pytest.fixture
def say(qt_app, library):  # noqa: F811
    _, service, ids, _ = library
    player = Player()
    vm = FeedbackViewModel(service, player, service.event_bus)
    return SimpleNamespace(vm=vm, player=player, service=service, ids=ids, bus=service.event_bus)


def test_the_heart_is_about_the_current_song(say):
    changes = QSignalSpy(say.vm.current_changed)
    assert not say.vm.currentFavorite
    say.vm.toggleCurrentFavorite()
    assert say.service.opinions() == {}, 'there is no song'
    say.player.play(say.ids[0])
    say.vm.toggleCurrentFavorite()
    assert say.vm.currentFavorite and say.service.opinions() == {say.ids[0]: 'favorite'}
    say.player.play(say.ids[1])
    assert not say.vm.currentFavorite
    say.player.play(say.ids[0])
    say.vm.toggleCurrentFavorite()
    assert not say.vm.currentFavorite and say.service.opinions() == {}
    assert changes.count() >= 5


def test_the_opinion_of_several_songs_is_one_they_share(say):
    a, b, c, _ = say.ids
    changes = QSignalSpy(say.vm.opinions_changed)
    assert say.vm.opinionOf([]) == say.vm.opinionOf([a, b]) == ''
    say.vm.setOpinion([a, b], 'favorite')
    assert say.vm.opinionOf([a, b]) == 'favorite' and say.vm.opinionOf([a, b, c]) == ''
    say.vm.setOpinion([c], 'less')
    assert say.vm.opinionOf([c]) == 'less' and say.vm.opinionOf([a, c]) == ''
    say.vm.setOpinion([a, c], '')
    assert say.service.opinions() == {b: 'favorite'} and changes.count() == 3 == say.vm.revision


def test_what_was_said_before_and_what_is_said_elsewhere(say):
    a, b, *_ = say.ids
    say.service.set_opinion([a], 'favorite')
    again = FeedbackViewModel(say.service, say.player, say.bus)
    say.player.play(b)
    assert again.opinionOf([a]) == 'favorite' and not again.currentFavorite
    say.service.set_opinion([b], 'favorite')
    assert again.currentFavorite and say.vm.currentFavorite
    # Another song can get the id of one that was deleted.
    say.bus.emit('track.deleted', b)
    assert not again.currentFavorite and again.opinionOf([a]) == 'favorite'


def test_a_library_that_cannot_be_written_to_says_so(say, monkeypatch):
    def fail(*args):
        raise OperationalError('', {}, Exception('database is locked'))
    monkeypatch.setattr(say.service, 'set_opinion', fail)
    errors = QSignalSpy(say.vm.error)
    say.vm.setOpinion([say.ids[0]], 'favorite')
    assert errors.count() == 1 and say.vm.opinionOf([say.ids[0]]) == ''
