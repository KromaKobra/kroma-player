import QtQuick
import Quilt.Style as S
import "../controls"
import "Workspace.js" as Workspace

// The pages to choose from, in the sections of the sidebar. The menus that open a new
// panel have one, so that a panel is never made without a page. refresh() fills it,
// before it is opened.
S.Menu {
    id: menu
    property var shell                  // the DockShell
    // Which pages are listed: function(page) that is true for those that are.
    property var listed: () => true
    signal chosen(string page)

    readonly property Component heading: MenuHeading { }
    readonly property Component row: ActionMenuItem {
        property string page
        text: Workspace.titleOf(page)
        iconName: Workspace.iconOf(page)
        onTriggered: menu.chosen(page)
    }
    function refresh() {
        while (count) removeItem(itemAt(0))
        for (const section of Workspace.listed()) {
            const pages = section.pages.filter(listed)
            if (pages.length) addItem(heading.createObject(contentItem, { text: section.name }))
            for (const page of pages) addItem(row.createObject(contentItem, { page: page }))
        }
    }
}
