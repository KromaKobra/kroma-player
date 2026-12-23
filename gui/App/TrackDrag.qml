pragma Singleton
import QtQuick

// The tracks a hand is carrying, anywhere in Kroma. TrackGestures picks them up and lets
// them go. CarriedTracks draws them, one in each window, and drops them. A TrackDrop is a
// place that takes them.
QtObject {
    id: root

    // { table, order, uids, trackIds, entries, covers }, or null. See TrackTable.carryFrom().
    property var carried: null
    // The pointer, in the window that table is in.
    property point point

    property Item covers: null              // the CarriedTracks of that window, if it has one
    property int windows: 0                 // that have one
    // The desktop has them, which is the only way into another window. It draws them and
    // drops them then, and says when it is over. What is carried stays the same.
    property bool away: false

    // What is under the pointer is something else now, though the pointer has not moved.
    signal placesMoved()

    function pickUp(what, at) {
        away = false
        point = at
        carried = what
    }
    // Drops them where the pointer is, and says whether anything there took them.
    function letGo() {
        if (away) return false
        const taken = !!covers && covers.live && covers.drop()
        carried = null
        return taken
    }
    function cancel() { carried = null }

    // Puts them at the end of a playlist that is not open, and returns what to say about it.
    function addTo(playlistId, name, what) {
        const added = playlistsVM.addTracksToPlaylist(playlistId, what.trackIds)
        return Fmt.tracksAdded(added, new Set(what.trackIds).size, name)
    }
}
