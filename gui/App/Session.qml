pragma Singleton

import QtQuick
import Kroma.Settings 1.0

// Where the listener was: the page, the Settings tab and the Library's face.
//
// Kept in session.json, so deleting it resets the app to a fresh-looking launch
// without touching a single preference. The keys and defaults are the ones the
// GUI has always stored. See ViewPrefs.qml for why these are real properties.
QtObject {
    id: root

    // Guards the writeback, as in ViewPrefs.qml.
    property bool _ready: false
    Component.onCompleted: _ready = true

    property int navIndex: SettingsStore.sessionValue("navIndex", 0)
    onNavIndexChanged: if (root._ready) SettingsStore.setSessionValue("navIndex", navIndex)

    // Which of the Settings page's tabs was last open. Restored for the
    // same reason `navIndex` is: the app reopens where you left it, and a
    // sub-page is no different.
    property int settingsTab: SettingsStore.sessionValue("settingsTab", 0)
    onSettingsTabChanged: if (root._ready) SettingsStore.setSessionValue("settingsTab", settingsTab)

    // Which face the Library page is showing: 0 = tracks, 1 = artists,
    // 2 = albums. Albums were added last and took the next index, so a
    // stored 1 still means artists and no preference had to be migrated. An
    // index rather than a name because it is a Pill index at both ends, and
    // a string would need a lookup table in each direction to say the same
    // thing. Same reasoning as `navIndex` and `settingsTab`.
    property int libraryMode: SettingsStore.sessionValue("libraryMode", 0)
    onLibraryModeChanged: if (root._ready) SettingsStore.setSessionValue("libraryMode", libraryMode)
}
