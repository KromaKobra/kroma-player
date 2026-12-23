import QtQuick
import Quilt.Style as S
import QtQuick.Controls
import App
import "../controls"
import "../tracks"
import "../tracks/TrackColumns.js" as Catalog

// Artist and album adapters supply their own model, delegate and labels.
Item {
    id: root
    readonly property S.ThemeInstance theme: S.ThemeScope.instance
    readonly property S.Part artworkShape: S.Part { name: "artwork"; kind: S.Part.Item; theme: S.ThemeScope.instance; showFace: false }
    required property string viewKey
    required property var model
    required property Component delegate
    property bool active: false
    readonly property int sideMargin: width < 420 ? theme.metrics.spacing : theme.metrics.spacingHuge
    property var columnLayout: null
    property bool allowCreate: false
    property Component emptyAction: null
    property var contextMenu: ownMenu
    readonly property var selectedIds: selection.selectedIds
    readonly property var activeView: collection.activeView
    property var menuEntity: ({})
    signal openRequested(int entityId, string coverHash)
    signal editRequested(int entityId)
    signal contextRequested(var entity)
    signal createRequested()

    LibrarySelection { id: selection; model: root.model }
    function handleClick(uid, ctrl, shift) {
        selection.click(uid, ctrl, shift)
        if (active) TrackSelection.use(root)
        if (!ctrl && !shift && selectedIds.size === 1) picked(uid)
    }
    function clearSelection() { selection.clear() }
    function prepareActivation(uid) {
        selection.activate(uid)
        if (active) TrackSelection.use(root)
        acted()
    }
    // For going through it row by row. See TrackSelection.
    readonly property string recordKind: viewKey
    signal picked(var uid)
    signal acted()
    signal renewed()
    Connections {
        target: root.model
        function onModelReset() { root.renewed() }
    }
    function uidAt(row) { return model.uidAt(row) }
    function rowOfUid(uid) { return selection.rowOf(uid) }
    function recordAt(row) { return Math.max(0, model.uidAt(row)) }
    function choose(uid) {
        selection.choose(uid)
        if (active) TrackSelection.use(root)
        activeView?.positionViewAtIndex(rowOfUid(uid), GridView.Contain)
    }
    // The details panel describes tracks, and a selected artist is not one.
    function reportSelection() { sidebarVM.setSelection([]) }
    function playEntity(uid) {
        selection.deselectTimer.stop()
        playerVM.playCollection(model.playbackEntries([uid]), -1, null)
    }
    function openContext(uid) {
        prepareActivation(uid)
        menuEntity = model.entity(uid)
        contextRequested(menuEntity)
        contextMenu.entries = model.playbackEntries(Array.from(selectedIds))
        contextMenu.selectionCount = selectedIds.size
        contextMenu.inDetail = false
        contextMenu.contentType = root.viewKey
        contextMenu.contentId = uid
        contextMenu.popup()
    }
    onActiveChanged: {
        if (active) TrackSelection.show(root)
        else TrackSelection.hide(root)
    }
    Connections {
        target: BrowsePanels.dock
        function onArranging() { if (root.active) collection.hold() }
    }
    Component.onDestruction: TrackSelection.hide(root)
    LibraryCollectionMenu {
        id: ownMenu
        // Not the one in use when the page brought its own.
        objectName: root.contextMenu === ownMenu ? root.viewKey + "CollectionMenu" : ""
        onOpenRequested: root.openRequested(root.menuEntity.id, root.menuEntity.coverHash)
        onEditRequested: root.editRequested(root.menuEntity.id)
    }
    readonly property int headerHeight: !ViewPrefs[viewKey + "Grid"] && columnLayout && count > 0 ? 24 : 0
    readonly property real leadWidth: Catalog.NUM_W + theme.metrics.spacing
        + (activeView && activeView.listMode ? activeView.artSize
           : ViewPrefs[viewKey + "Compact"] ? 30 : 48) + theme.metrics.spacing
    function pushBudget() {
        if (columnLayout) columnLayout.setBudget(collection.width - 16 - leadWidth, theme.metrics.spacing)
    }
    onColumnLayoutChanged: pushBudget()
    onLeadWidthChanged: pushBudget()
    property string emptyIcon: ""
    property string emptyTitle: ""
    property string emptyDescription: ""
    property bool roundArtwork: false
    property real artworkRadius: artworkShape.style?.radius ?? theme.metrics.radius
    readonly property int count: collection.count
    readonly property int tileSize: Math.max(120, Math.min(300, ViewPrefs[viewKey + "TileSize"]))
    function openOptions(anchor) { options.openFor(anchor) }
    function openSort(anchor) { sortMenu.openFor(anchor) }

    // Navigation refreshes the model to pick up library changes. A reset should
    // not move the user away from the rows they were browsing on this page.
    function refresh() {
        collection.hold()
        root.model.refresh()
    }

    Binding { target: root.model; property: "sortField"; value: ViewPrefs[root.viewKey + "Sort"] }
    Binding { target: root.model; property: "sortAscending"; value: ViewPrefs[root.viewKey + "SortAsc"] }

    ViewOptionsMenu {
        id: options
        objectName: root.viewKey + "ViewOptionsMenu"
        viewKey: root.viewKey
        viewportWidth: collection.activeView ? collection.activeView.width : collection.width
        leadingSeparator: root.allowCreate
        ActionMenuItem {
            text: "New playlist…"; iconName: "plus"
            visible: root.allowCreate; height: visible ? implicitHeight : 0
            onTriggered: root.createRequested()
        }
    }
    CollectionSortMenu {
        id: sortMenu
        viewKey: root.viewKey
    }
    TrackColumnHeader {
        visible: root.headerHeight > 0
        height: root.headerHeight
        anchors.left: parent.left; anchors.right: parent.right
        sideMargin: root.sideMargin + 8
        leadWidth: root.leadWidth
        trailWidth: 0
        layout: root.columnLayout
        title: sortField === "primaryArtists" ? "Artists" : "Name"
        titleFields: root.viewKey === "album" ? ["name", "primaryArtists"] : ["name"]
        sortDirections: ({name: true, primaryArtists: true, trackCount: false,
                          totalDuration: false, isComplete: false, releaseDate: false})
        sortField: ViewPrefs[root.viewKey + "Sort"]
        sortAscending: ViewPrefs[root.viewKey + "SortAsc"]
        onSortRequested: function(field, ascending) {
            ViewPrefs[root.viewKey + "SortAsc"] = ascending
            ViewPrefs[root.viewKey + "Sort"] = field
        }
        target: root.activeView && root.activeView.listMode ? root.activeView : null
    }
    LibraryCollectionView {
        id: collection
        inUse: root.active
        moving: !!BrowsePanels.dock?.leaving
        anchors.top: parent.top
        anchors.left: parent.left
        anchors.right: parent.right
        anchors.bottom: parent.bottom
        anchors.topMargin: root.headerHeight
        controller: root
        onWidthChanged: root.pushBudget()
        anchors.leftMargin: root.sideMargin
        anchors.rightMargin: root.sideMargin
        model: root.model
        delegate: root.delegate
        viewObjectName: root.viewKey + "CollectionView"
        scrollBarInset: root.sideMargin
        listMode: !ViewPrefs[root.viewKey + "Grid"]
        compact: ViewPrefs[root.viewKey + "Compact"]
        tileSize: root.tileSize
        artworkRadius: root.artworkRadius
        roundArtwork: root.roundArtwork
        LibraryEmptyState {
            anchors.centerIn: parent
            visible: collection.count === 0
            iconName: root.emptyIcon
            title: root.emptyTitle
            description: root.emptyDescription
            Loader {
                anchors.horizontalCenter: parent.horizontalCenter
                sourceComponent: root.emptyAction
            }
        }
    }
}
