import QtQuick
import Quilt.Style as S
import QtQuick.Window

// One live layout per collection. Switching preserves the first visible item;
// tab navigation retains the entire component and its scroll position.
Item {
    id: root
    readonly property S.ThemeInstance theme: S.ThemeScope.instance
    property var controller: null
    property real scrollBarInset: 0
    required property var model
    required property Component delegate
    property bool listMode: false
    property bool compact: false
    property int tileSize: 200
    property int artworkPadding: theme.metrics.spacingSmall
    property int labelHeight: 48
    property real artworkRadius: theme.metrics.radius
    property bool roundArtwork: false
    property string viewObjectName: ""
    readonly property var activeView: layout.item
    readonly property int count: activeView ? activeView.count : 0

    property bool _ready: false
    property int _firstVisible: 0
    property int _focusedIndex: -1

    function changeLayout() {
        var previous = layout.item
        if (previous) {
            _firstVisible = Math.max(0, Math.floor((previous.contentY - previous.originY)
                                / previous.cellHeight) * previous.columns)
            _focusedIndex = -1
            var focused = previous.Window.window ? previous.Window.window.activeFocusItem : null
            while (focused && focused !== previous.contentItem) {
                if (focused.parent === previous.contentItem && focused.index !== undefined) {
                    _focusedIndex = focused.index
                    break
                }
                focused = focused.parent
            }
        }
        layout.sourceComponent = listMode ? listLayout : gridLayout
    }

    // Keeps the first row in sight where it is through a change of the model or of
    // the width. With fewer in a row the same item is further down, so it is the
    // item that is kept and not the distance. What was held when the page was
    // left waits until it is gone back to, which may be beside another view.
    property bool inUse: true
    // The width is on its way to another. The row is held until it gets there, and not
    // only through its first step.
    property bool moving: false
    property var _held: null
    // Where it was before the last change of the width moved it, to be there again once the
    // width is back. It holds until someone scrolls.
    property var _before: null
    onInUseChanged: hold()
    onMovingChanged: if (!moving) Qt.callLater(release)
    Connections {
        target: root.moving ? layout.item : null
        function onColumnsChanged() { root.release() }
        function onCellHeightChanged() { root.release() }
    }
    function hold() {
        var view = layout.item
        if (view && !_held) {
            var still = _before && _before.view === view && Math.abs(view.contentY - _before.y) < 1
            _held = { view: view, columns: still ? _before.columns : view.columns, y: view.contentY,
                      rows: still ? _before.rows : (view.contentY - view.originY) / view.cellHeight }
        }
        Qt.callLater(release)
    }
    function release() {
        var held = _held
        if (!held || !inUse) return
        var view = layout.item
        if (!moving || held.view !== view) _held = null
        if (held.view !== view) return
        view.forceLayout()
        var rows = view.columns === held.columns ? held.rows
            : Math.floor(Math.floor(held.rows) * held.columns / view.columns)
        view.contentY = view.originY + Math.max(0, Math.min(rows * view.cellHeight, view.contentHeight - view.height))
        if (view.shifted) view.shifted(view.contentY - held.y)
        held.y = view.contentY
        _before = view.columns === held.columns ? null : held
    }

    onListModeChanged: if (_ready) changeLayout()
    Component.onCompleted: { _ready = true; changeLayout() }

    Loader {
        id: layout
        anchors.fill: parent
        onLoaded: {
            var view = item
            Qt.callLater(function() {
                if (layout.item !== view || view.count === 0) return
                view.forceLayout()
                view.positionViewAtIndex(Math.min(root._firstVisible, view.count - 1), ListView.Beginning)
                if (root._focusedIndex >= 0) {
                    view.currentIndex = Math.min(root._focusedIndex, view.count - 1)
                    if (view.currentItem) view.currentItem.forceActiveFocus(Qt.OtherFocusReason)
                }
            })
        }
    }
    Component {
        id: gridLayout
        LibraryGrid {
            objectName: root.viewObjectName
            controller: root.controller
            scrollBarInset: root.scrollBarInset
            model: root.model
            delegate: root.delegate
            tileSize: root.tileSize
            artworkPadding: root.artworkPadding
            labelHeight: root.labelHeight
            artworkRadius: root.artworkRadius
            roundArtwork: root.roundArtwork
        }
    }
    Component {
        id: listLayout
        LibraryList {
            objectName: root.viewObjectName
            controller: root.controller
            scrollBarInset: root.scrollBarInset
            model: root.model
            delegate: root.delegate
            compact: root.compact
            artworkRadius: root.artworkRadius
            roundArtwork: root.roundArtwork
        }
    }
}
