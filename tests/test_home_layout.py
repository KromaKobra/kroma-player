"""Which widgets Home has, how they are arranged, and what is saved of that."""
import pytest

from app.activity.widgets import DEFAULT, WIDGETS, Layout
from app.queue.entries import HOME_WIDGETS


def names(layout):
    return [widget.name for widget, _ in layout.shown()]


def sizes(layout):
    return {widget.name: size for widget, size in layout.shown()}


def test_the_catalogue():
    assert len({widget.name for widget in WIDGETS}) == len(WIDGETS)
    for widget in WIDGETS:
        assert widget.title and widget.about and set(widget.sizes) <= {'half', 'full'} and widget.size in widget.sizes
    # A play says which widget it was started from, and only names the queue knows are kept.
    assert {widget.name for widget in WIDGETS} <= HOME_WIDGETS


def test_what_home_has_before_anyone_arranges_it():
    layout = Layout()
    assert [(widget.name, size) for widget, size in layout.shown()] == list(DEFAULT)
    assert layout.saved() is None
    assert names(layout)[:2] == ['continue_listening', 'last_7_days']
    # What is not on it can be added.
    assert set(names(layout)) | {widget.name for widget in layout.addable()} == {widget.name for widget in WIDGETS}
    assert not set(names(layout)) & {widget.name for widget in layout.addable()}


def test_moving():
    layout = Layout([dict(name=name) for name in ('last_7_days', 'recently_added', 'jump_back_in', 'overlooked')])
    assert layout.move('last_7_days', 2)
    assert names(layout) == ['recently_added', 'jump_back_in', 'last_7_days', 'overlooked']
    assert layout.move('overlooked', 0)
    assert names(layout) == ['overlooked', 'recently_added', 'jump_back_in', 'last_7_days']
    for name, to in (('overlooked', 0), ('overlooked', -1), ('last_7_days', 4), ('nothing', 1), ('top_artists', 1)):
        assert not layout.move(name, to), (name, to)
    assert names(layout) == ['overlooked', 'recently_added', 'jump_back_in', 'last_7_days']


def test_resizing_hiding_and_adding():
    layout = Layout([dict(name='last_7_days', size='half'), dict(name='continue_listening')])
    assert layout.resize('last_7_days') and sizes(layout)['last_7_days'] == 'full'
    assert layout.resize('last_7_days') and sizes(layout)['last_7_days'] == 'half'
    assert not layout.resize('continue_listening'), 'it has only one size'
    assert layout.hide('last_7_days') and names(layout) == ['continue_listening']
    assert not layout.hide('last_7_days')
    assert layout.add('top_artists') and names(layout) == ['continue_listening', 'top_artists']
    assert not layout.add('top_artists') and not layout.add('nothing')
    assert layout.hide('continue_listening') and layout.hide('top_artists')
    assert names(layout) == [] == layout.saved(), 'an empty Home is a choice too'
    assert names(Layout(layout.saved())) == []


def test_an_arrangement_is_the_same_after_a_restart():
    layout = Layout()
    layout.move('recently_added', 1)
    layout.resize('last_7_days')
    layout.hide('overlooked')
    layout.add('when_you_listen')
    again = Layout(layout.saved())
    assert again.shown() == layout.shown() and again.saved() == layout.saved()


def test_resetting_leaves_nothing_saved():
    """So that a later version can change what Home has to begin with."""
    layout = Layout([dict(name='overlooked')])
    assert layout.reset()
    assert layout.saved() is None and layout.shown() == Layout().shown()
    assert not layout.reset()


def test_widgets_of_a_later_version_are_kept_and_not_shown():
    newer = dict(name='concerts_nearby', size='third', radius=50)
    layout = Layout([dict(name='overlooked'), newer, dict(name='recently_added', size='full', rows=2), dict(name='jump_back_in')])
    assert names(layout) == ['overlooked', 'recently_added', 'jump_back_in']
    layout.move('jump_back_in', 0)
    layout.resize('recently_added')
    layout.hide('overlooked')
    layout.add('last_7_days')
    assert names(layout) == ['jump_back_in', 'recently_added', 'last_7_days']
    saved = layout.saved()
    assert newer in saved
    assert dict(name='recently_added', size='half', rows=2) in saved
    assert saved.index(newer) < [one['name'] for one in saved].index('recently_added')


def test_a_new_widget_moves_nothing():
    """A version with more widgets offers them, and leaves an arrangement alone."""
    saved = [dict(name='recently_added', size='half')]
    layout = Layout(saved)
    assert names(layout) == ['recently_added'] and layout.saved() == saved
    assert 'overlooked' in {widget.name for widget in layout.addable()}


@pytest.mark.parametrize('saved', ['text', 5, dict(name='overlooked'), True])
def test_something_else_is_no_arrangement(saved):
    assert Layout(saved).shown() == Layout().shown()


def test_what_makes_no_sense_in_one_is_passed_over():
    layout = Layout([None, 'overlooked', dict(), dict(name=5), dict(name='overlooked', size='tiny'),
                     dict(name='overlooked', size='half'), dict(name='continue_listening', size='half')])
    assert names(layout) == ['overlooked', 'continue_listening']
    assert sizes(layout) == dict(overlooked='full', continue_listening='full')
