pragma Singleton
import QtQuick

// The way to a second artist, album or playlist on screen, for a menu that sits
// nowhere near the dock. The dock names itself here while it exists, and in a
// window without one there is nothing to offer.
QtObject {
    readonly property var kinds: ["artist", "album", "playlist"]
    property Item dock: null
    readonly property bool available: dock !== null
    function open(kind, id) { if (dock) dock.browse(kind, id) }
}
