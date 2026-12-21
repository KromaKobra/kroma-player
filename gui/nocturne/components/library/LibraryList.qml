import QtQuick
import Quilt.Style as S
import QtQuick.Controls
import App
import "../artwork"

// The same native, pooled list is also used by TrackTable's specialized rows.
ListView {
    id: root
    readonly property S.ThemeInstance theme: S.ThemeScope.instance
    ScrollGesture { target: root }
    property var controller: null
    property real scrollBarInset: 0
    property bool compact: false
    property int rowHeight: compact ? 44 : 68
    property int artworkPadding: 8
    property real artworkRadius: theme.metrics.radius
    property bool roundArtwork: false
    property int artSize: compact ? 30 : 48
    readonly property bool listMode: true
    readonly property int columns: 1
    readonly property real cellWidth: width
    readonly property int cellHeight: rowHeight
    property alias artMask: sharedMask

    clip: true
    reuseItems: true
    cacheBuffer: rowHeight * 12
    maximumFlickVelocity: 6000
    flickDeceleration: 3000

    LibrarySelectionBackground { view: root }

    CornerMask {
        id: sharedMask
        width: root.artSize
        height: width
        radius: root.roundArtwork ? width / 2 : root.artworkRadius
    }
    // Outside the clipped viewport so a padded list can still reach the edge.
    ScrollBar.vertical: PaneScrollBar {
        parent: root.parent
        anchors.top: root.top
        anchors.bottom: root.bottom
        anchors.right: root.right
        anchors.rightMargin: -root.scrollBarInset
        visible: root.visible && needed
    }
}
