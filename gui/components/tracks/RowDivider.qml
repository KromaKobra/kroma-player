import QtQuick
import Quilt.Style as S
import Quilt.Controls as C

/* A heading in a gap between two rows of a TrackTable.
 *
 * Not a row. The table's drag code multiplies row numbers by one row height, so
 * a row of any other height, or one the model does not have, would break it. The
 * table leaves the gap (see its `gapsFor`, which has to name the same row), and
 * this fills it.
 *
 * It holds on to the row below it and goes wherever that goes. Working its place
 * out from the row number would be simpler, and wrong: a ListView moves its first
 * row about while the rest are changing, and does not always say so.
 *
 * Which row that is changes as songs play and move. The heading then glides from
 * where it was, for as long as the rows do and along the same curve, so that one
 * whose place has not changed stays still while the rows pass beneath it.
 */
Item {
    id: root
    readonly property S.ThemeInstance theme: S.ThemeScope.instance

    // The TrackTable it lies in.
    required property var table
    // The row it lies above.
    property int row: 0
    property string text: ""
    property bool shown: true

    parent: table.rowLayer
    // Over the rows, but under one that is being dragged.
    z: 1
    x: table.sideMargin
    y: (_below ? _below.y + _lower + _lag : _from - _scroll) - height
    width: table.width - 2 * table.sideMargin
    height: table.gapHeight

    // Without a row to hold on to, it is off screen.
    visible: shown && _placed

    // The row it holds on to, how much lower than that the gaps have the row
    // drawn, and how far it still is from there.
    property Item _below: null
    property real _lower: 0
    property real _lag: 0
    readonly property real _gaps: table.gapsAbove(row)
    // Where on screen it ended when it last let go, and whether it was anywhere.
    // On screen, because the list can scroll itself while it moves its rows.
    property real _from: 0
    readonly property real _scroll: parent ? parent.y : 0
    property bool _placed: false
    // Taking hold has to wait until the list has laid its rows out, which it
    // does just before it draws them.
    property bool _looking: false

    Component.onCompleted: _look()
    onRowChanged: _letGo()
    on_GapsChanged: _letGo()
    onShownChanged: {
        _placed = false
        _letGo()
        // Gone at once, but faded in: when it goes, whatever comes after it is
        // already moving into its place.
        if (shown)
            fadeIn.restart()
    }

    function _letGo() {
        _from = y + height + _scroll
        settle.stop()
        _below = null
        _look()
    }

    function _look() {
        _looking = true
        if (root.Window.window)
            root.Window.window.update()
    }

    function _takeHold() {
        var item = shown ? table.rowItem(row) : null
        // Not laid out yet, or far off screen. Looking again costs nothing.
        _looking = shown && !item
        if (item && item === _below)
            return
        // One it lost to scrolling is not one it let go of, and there is nothing
        // to glide from.
        var glides = item && _placed && !_below
        _lower = _gaps
        _lag = glides ? _from - _scroll - item.y - _lower : 0
        _below = item
        _placed = item !== null
        if (_lag !== 0)
            settle.restart()
    }

    NumberAnimation {
        id: settle
        target: root
        property: "_lag"
        to: 0
        duration: theme.motion.duration
        easing.type: theme.motion.easing
    }

    NumberAnimation {
        id: fadeIn
        target: root
        property: "opacity"
        from: 0
        to: 1
        duration: theme.motion.duration
        easing.type: theme.motion.easing
    }

    Connections {
        target: root.Window.window
        enabled: root._looking
        function onAfterAnimating() { root._takeHold() }
    }

    Connections {
        target: root.table.listVM
        function onRowsInserted() { root._letGo() }
        function onRowsRemoved() { root._letGo() }
        function onRowsMoved() { root._letGo() }
        // Different rows, so nothing to glide from.
        function onModelReset() {
            root._placed = false
            root._letGo()
        }
    }

    Connections {
        target: root.table
        // In step with the rows, which have just set off.
        function onArranged() { root._takeHold() }
        // Rows come and go as the list scrolls, and a row object that went can
        // come back as another row.
        function onScrolled() { root._look() }
    }

    C.Label {
        id: label
        width: Math.min(implicitWidth, parent.width)
        anchors.verticalCenter: parent.verticalCenter
        text: root.text
        // An album can be called anything, tags included.
        textFormat: Text.PlainText
        elide: Text.ElideRight
        textStyle: "caption"
        font.weight: Font.DemiBold
        Accessible.role: Accessible.Heading
        Accessible.name: text
    }

    Rectangle {
        anchors.left: label.right
        anchors.leftMargin: theme.metrics.spacing
        anchors.right: parent.right
        anchors.verticalCenter: parent.verticalCenter
        visible: width > 0
        height: 1
        color: theme.palette.border
    }
}
