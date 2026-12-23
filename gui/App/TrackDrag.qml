pragma Singleton
import QtQuick

// The tracks a hand is carrying, anywhere in Kroma. TrackGestures picks them up and lets
// them go. CarriedTracks draws them, one in each window, and drops them.
QtObject {
    id: root

    // { table, uids, trackIds, entries, covers }, or null. See TrackTable.carryFrom().
    property var carried: null
    // The pointer, in the window that table is in.
    property point point

    property Item covers: null              // the CarriedTracks of that window, if it has one

    function pickUp(what, at) {
        point = at
        carried = what
    }
    // Drops them where the pointer is, and says whether anything there took them.
    function letGo() {
        const taken = !!covers && covers.live && covers.drop()
        carried = null
        return taken
    }
    function cancel() { carried = null }
}
