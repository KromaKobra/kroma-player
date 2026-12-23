import QtQuick
import Quilt.Style as S
import Quilt.Controls as C
import App

// The logo, Back and Forward, and the search box, in the leading slot of Quilt’s title
// bar. The arrows are for the whole window: they take back the last page change, in
// whichever panel it was, or closing a panel.
Item {
    id: root
    readonly property S.ThemeInstance theme: S.ThemeScope.instance
    property real sidebarWidth: 240
    property Item sidebarToggleControl: null
    readonly property bool sidebarHovered: sidebarHover.hovered
    // What each arrow does, to go after its name (" to Queue"), or "" for nothing.
    property string backTo: ""
    property string forwardTo: ""
    property alias searchText: search.text
    property string searchPlaceholder: "Search music…"
    signal stepRequested(int by)
    // For the list behind an arrow, to open under it.
    signal historyRequested(int by, Item arrow)
    signal searchEdited(string text)
    signal searchAccepted(string text)
    signal searchDismissed()
    implicitHeight: theme.metrics.titleBarHeight

    function focusSearch() { search.forceActiveFocus(); search.selectAll() }
    Keys.onEscapePressed: root.searchDismissed()
    // Align with the rail across Quilt's leading slot inset.
    transform: Translate { x: -6 }

    // Passive observation spans the sidebar's header without taking presses
    // away from native dragging or the rail's floating collapse control.
    Item {
        width: root.sidebarWidth
        height: root.height
        HoverHandler { id: sidebarHover }
    }

    Item {
        id: brand
        width: root.sidebarWidth
        height: parent.height
        // Use the rail's displayed width so resizing and interrupted springs
        // keep the logo in step with the sidebar icons and collapse control.
        readonly property real collapseProgress: 1 - Math.max(0, Math.min(1,
            (root.sidebarWidth - 100) / 100))
        Image {
            id: appLogo
            objectName: "appLogo"
            // Keep the icon column's center fixed when the logo size changes.
            x: 32 - width / 2
            anchors.verticalCenter: parent.verticalCenter
            width: 26; height: 26
            // Scale around the icon column's center without decoding a new
            // texture on each frame or adding a second animation.
            scale: (20 + 6 * brand.collapseProgress) / width
            source: "../../assets/icon.png"
            sourceSize: Qt.size(52, 52)
            fillMode: Image.PreserveAspectFit
            smooth: true
        }
        C.Label {
            objectName: "brandTitle"
            x: appLogo.x + appLogo.width / 2 + appLogo.width * appLogo.scale / 2 + 10
            opacity: 1 - brand.collapseProgress
            visible: width > 0 && opacity > 0
            // Reserve space only as the live control fades into this line.
            // Follow its presentation values so hover reversals and sidebar
            // resizing need no separate animation or delayed layout update.
            readonly property real controlOverlap: root.sidebarToggleControl
                ? Math.max(0, Math.min(y + height,
                    root.sidebarToggleControl.y + root.sidebarToggleControl.height)
                    - Math.max(y, root.sidebarToggleControl.y)) / Math.max(1, height)
                : 0
            readonly property real controlInset: root.sidebarToggleControl
                ? root.sidebarToggleControl.opacity * controlOverlap
                    * Math.max(0, root.sidebarWidth - 12
                        - (root.sidebarToggleControl.x - 8))
                : 0
            width: Math.max(0, Math.min(implicitWidth,
                root.sidebarWidth - 12 - x - controlInset))
            elide: Text.ElideRight
            anchors.verticalCenter: parent.verticalCenter
            text: "Kroma Player"
            textStyle: "bodyStrong"
        }
    }

    component Arrow: C.IconButton {
        id: arrow
        required property int by
        required property string word
        required property string keys
        required property string to
        iconName: by < 0 ? "chevron-left" : "chevron-right"
        tip: word + to + " (" + keys + ")"
        enabled: to !== ""
        // Pressed with either button, which also puts the tooltip away.
        down: pressed || other.pressed
        onClicked: root.stepRequested(by)
        Keys.onMenuPressed: root.historyRequested(by, arrow)
        MouseArea {
            id: other
            anchors.fill: parent
            acceptedButtons: Qt.RightButton
            onClicked: root.historyRequested(arrow.by, arrow)
        }
    }
    Row {
        id: arrows
        x: root.sidebarWidth + 16
        anchors.verticalCenter: parent.verticalCenter
        spacing: theme.metrics.spacingTiny
        Arrow {
            objectName: "navigationBackButton"
            by: -1; word: "Back"; keys: "Alt+Left"; to: root.backTo
        }
        Arrow {
            objectName: "navigationForwardButton"
            by: 1; word: "Forward"; keys: "Alt+Right"; to: root.forwardTo
        }
    }

    C.TextField {
        live: true
        id: search
        objectName: "globalSearchField"
        x: arrows.x + arrows.width + theme.metrics.spacing
        anchors.verticalCenter: parent.verticalCenter
        // Reserve a useful native drag strip even at the minimum width.
        width: Math.max(120, Math.min(480, root.width - x - 60))
        height: 36
        search: true
        Accessible.name: "Search music"
        placeholderText: root.searchPlaceholder
        onEdited: function (text) { root.searchEdited(text) }
        onAccepted: root.searchAccepted(text)
    }
}
