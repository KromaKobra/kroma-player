pragma Singleton
import QtQuick
import "../components/docking/Workspace.js" as Workspace

// The way to a panel of its own for an artist, album or playlist, for a menu that
// sits nowhere near the dock. The dock names itself here while it exists, and in a
// window without one there is nothing to offer.
QtObject {
    readonly property var kinds: Workspace.kinds
    property Item dock: null
    readonly property bool available: dock !== null
    function open(kind, id) { if (dock) dock.add({ view: Workspace.views[kind], entityId: id }) }
}
