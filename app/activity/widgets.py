"""The widgets of Home: what there is to choose from, and how they are arranged.

A widget's name is saved in the settings and with every play started from it, so
it is never changed and never given to another widget.
"""
from dataclasses import dataclass


@dataclass(frozen=True, slots=True)
class Widget:
    name: str
    title: str
    about: str                      # said when it can be added, and while it is empty
    kind: str                       # what draws it, see HomeWidget.qml
    size: str = 'full'              # to begin with
    sizes: tuple = ('half', 'full')
    # Suggestions hold still for a day because what was suggested is recorded. With
    # nothing being recorded they are left out.
    recorded: bool = False


WIDGETS = (
    Widget('continue_listening', 'Continue listening', 'The current song and what is left of the queue', 'continue', sizes=('full',)),
    Widget('last_7_days', 'Last 7 days', 'How long you listened each day', 'week', 'half'),
    Widget('jump_back_in', 'Jump back in', 'Albums, artists and playlists you played lately', 'cards'),
    Widget('recently_played', 'Recently played', 'The last songs you played', 'tracks'),
    Widget('on_rotation', 'On rotation', 'Songs you keep coming back to', 'tracks'),
    Widget('recently_added', 'Recently added', 'Songs added in the last 30 days', 'tracks'),
    Widget('rediscover', 'Rediscover', 'Songs you played often, and not for a while', 'tracks', recorded=True),
    Widget('overlooked', 'Overlooked', 'Songs in your library that you have never played', 'tracks', recorded=True),
    Widget('more_from_artists', 'More from artists you play', 'Songs you hardly know, by artists you do', 'tracks', recorded=True),
    Widget('from_playlists', 'From your playlists', 'Songs you put in a playlist and have not played lately', 'tracks', recorded=True),
    Widget('albums_on_rotation', 'Albums on rotation', 'Albums you played several songs of', 'cards'),
    Widget('top_artists', 'Top artists', 'Who you listened to most in the last 4 weeks', 'artists', 'half'),
    Widget('library_explored', 'Library explored', 'How much of your library you have played', 'explored', 'half'),
    Widget('when_you_listen', 'When you listen', 'Your hours of the week, over the last 4 weeks', 'hours', 'half'),
    Widget('weekly_recap', 'Weekly recap', 'The last whole week in numbers', 'recap', 'half'),
    Widget('album_today', 'Album for today', 'One album, and why', 'album', 'half', recorded=True),
    Widget('picks', 'Picks for today', 'A dozen songs that stay the same all day', 'tracks', recorded=True),
    Widget('favorites', 'Favorites', 'The songs you gave a heart', 'tracks'),
)
BY_NAME = {widget.name: widget for widget in WIDGETS}
#: Home until it is arranged, from the top.
DEFAULT = (
    ('continue_listening', 'full'), ('last_7_days', 'half'), ('album_today', 'half'), ('picks', 'full'),
    ('jump_back_in', 'full'), ('recently_added', 'full'))


class Layout:
    """Which widgets are on Home, from the top, and how wide each one is.

    It is a list of ``{name, size}``. What a later version put in it stays where it
    is and is not shown, so that going back a version costs nothing.
    """

    def __init__(self, saved=None):
        self._entries = None        # not arranged yet
        if isinstance(saved, list):
            self._entries, seen = [], set()
            for entry in saved:
                name = entry.get('name') if isinstance(entry, dict) else None
                if isinstance(name, str) and name not in seen:
                    seen.add(name)
                    self._entries.append(dict(entry))

    def _all(self):
        return self._entries if self._entries is not None else [dict(name=name, size=size) for name, size in DEFAULT]

    @staticmethod
    def _size(entry):
        widget = BY_NAME[entry['name']]
        return entry['size'] if entry.get('size') in widget.sizes else widget.size

    def shown(self):
        """Each widget with its size."""
        return [(BY_NAME[entry['name']], self._size(entry)) for entry in self._all() if entry['name'] in BY_NAME]

    def addable(self):
        there = {entry['name'] for entry in self._all()}
        return [widget for widget in WIDGETS if widget.name not in there]

    def saved(self):
        """What to keep, or None if there is nothing to: then Home is as it comes."""
        return None if self._entries is None else [dict(entry) for entry in self._entries]

    # Each of these says whether it changed anything.

    def move(self, name, to):
        """Put a widget at place *to* among the ones that are shown."""
        names = [widget.name for widget, _ in self.shown()]
        if name not in names or not 0 <= to < len(names) or names.index(name) == to:
            return False
        entries = self._all()
        moving = next(entry for entry in entries if entry['name'] == name)
        names.remove(name)
        entries.remove(moving)
        places = {entry['name']: n for n, entry in enumerate(entries)}
        entries.insert(places[names[to]] if to < len(names) else places[names[-1]] + 1, moving)
        self._entries = entries
        return True

    def resize(self, name):
        """The other width, for a widget that has two."""
        entries = self._all()
        entry = next((entry for entry in entries if entry['name'] == name and name in BY_NAME), None)
        if entry is None or len(BY_NAME[name].sizes) < 2:
            return False
        entry['size'] = 'full' if self._size(entry) == 'half' else 'half'
        self._entries = entries
        return True

    def hide(self, name):
        entries = [entry for entry in self._all() if entry['name'] != name]
        if name not in BY_NAME or len(entries) == len(self._all()):
            return False
        self._entries = entries
        return True

    def add(self, name):
        """At the end."""
        if name not in {widget.name for widget in self.addable()}:
            return False
        self._entries = [*self._all(), dict(name=name, size=BY_NAME[name].size)]
        return True

    def reset(self):
        changed, self._entries = self._entries is not None, None
        return changed


__all__ = ['BY_NAME', 'DEFAULT', 'WIDGETS', 'Layout', 'Widget']
