import QtQuick
import Quilt.Style as S
import QtQuick.Controls
import App
import "../controls"

// The same collection sorts are available from grid menus and list headers.
S.Menu {
    id: root
    required property string viewKey
    objectName: viewKey + "SortMenu"
    transformOrigin: Item.TopRight

    function openFor(anchor) {
        popup(anchor, anchor.width - width, anchor.height + theme.metrics.spacingTiny)
    }

    ButtonGroup { id: directions }
    S.MenuItem { text: "Sort by"; enabled: false }
    ActionMenuItem {
        objectName: root.viewKey + "Sort_trackCount"
        text: "Most tracks"
        iconName: ViewPrefs[root.viewKey + "Sort"] === "trackCount" ? "check" : ""
        onTriggered: ViewPrefs[root.viewKey + "Sort"] = "trackCount"
    }
    ActionMenuItem {
        objectName: root.viewKey + "Sort_name"
        text: "Name"
        iconName: ViewPrefs[root.viewKey + "Sort"] === "name" ? "check" : ""
        onTriggered: ViewPrefs[root.viewKey + "Sort"] = "name"
    }
    ActionMenuItem {
        objectName: root.viewKey + "Sort_dateAdded"
        text: "Date added"
        iconName: ViewPrefs[root.viewKey + "Sort"] === "dateAdded" ? "check" : ""
        onTriggered: ViewPrefs[root.viewKey + "Sort"] = "dateAdded"
    }
    ActionMenuItem {
        objectName: root.viewKey + "Sort_recentlyModified"
        text: "Recently modified"
        visible: root.viewKey === "playlist"; height: visible ? implicitHeight : 0
        iconName: ViewPrefs[root.viewKey + "Sort"] === "recentlyModified" ? "check" : ""
        onTriggered: {
            ViewPrefs[root.viewKey + "SortAsc"] = false
            ViewPrefs[root.viewKey + "Sort"] = "recentlyModified"
        }
    }
    ActionMenuItem {
        objectName: root.viewKey + "Sort_totalDuration"
        text: "Total time"
        iconName: ViewPrefs[root.viewKey + "Sort"] === "totalDuration" ? "check" : ""
        onTriggered: ViewPrefs[root.viewKey + "Sort"] = "totalDuration"
    }
    ActionMenuItem {
        objectName: root.viewKey + "Sort_primaryArtists"
        text: "Primary artists"
        visible: root.viewKey === "album"; height: visible ? implicitHeight : 0
        iconName: ViewPrefs[root.viewKey + "Sort"] === "primaryArtists" ? "check" : ""
        onTriggered: ViewPrefs[root.viewKey + "Sort"] = "primaryArtists"
    }
    ActionMenuItem {
        objectName: root.viewKey + "Sort_isComplete"
        text: "Complete albums"
        visible: root.viewKey === "album"; height: visible ? implicitHeight : 0
        iconName: ViewPrefs[root.viewKey + "Sort"] === "isComplete" ? "check" : ""
        onTriggered: ViewPrefs[root.viewKey + "Sort"] = "isComplete"
    }
    ActionMenuItem {
        objectName: root.viewKey + "Sort_releaseDate"
        text: "Release date"
        visible: root.viewKey === "album"; height: visible ? implicitHeight : 0
        iconName: ViewPrefs[root.viewKey + "Sort"] === "releaseDate" ? "check" : ""
        onTriggered: ViewPrefs[root.viewKey + "Sort"] = "releaseDate"
    }
    MenuSeparator {}
    ActionMenuItem {
        objectName: root.viewKey + "SortAscending"
        ButtonGroup.group: directions
        text: "Ascending"
        checkable: true
        checked: ViewPrefs[root.viewKey + "SortAsc"]
        iconName: checked ? "check" : ""
        onTriggered: ViewPrefs[root.viewKey + "SortAsc"] = true
    }
    ActionMenuItem {
        objectName: root.viewKey + "SortDescending"
        ButtonGroup.group: directions
        text: "Descending"
        checkable: true
        checked: !ViewPrefs[root.viewKey + "SortAsc"]
        iconName: checked ? "check" : ""
        onTriggered: ViewPrefs[root.viewKey + "SortAsc"] = false
    }
}
