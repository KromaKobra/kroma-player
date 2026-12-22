import QtQuick
import Quilt.Style as S
import Quilt.Controls as C

// The explanation of a setting, one hover away. Tab reaches it too, so it is
// not only there for a mouse.
//
// What has to be known before changing a setting does not belong in here: give
// the row a `description`, which is always on the page.
C.IconButton {
    id: root
    property string about: ""
    // The explanation itself is the button's own `text`, which nothing draws.

    iconName: "info"
    color: theme.palette.textTertiary
    implicitWidth: 24
    implicitHeight: 24
    Accessible.name: "About " + about
    Accessible.description: text

    S.Tip {
        text: root.text
        shown: root.hovered || root.visualFocus
        // It was pointed at to be read. The usual delay is for tooltips that
        // turn up on the way to something else.
        immediate: true
    }
}
