import QtQuick
import Quilt.Style as S
import "../controls"
import "Workspace.js" as Workspace

// The pages to choose from, in the sections of the sidebar. A panel's title opens one to
// choose what the panel shows, and the menus that open a new panel have one, so that a
// panel is never made without a page. refresh() fills it, before it is opened.
S.Menu {
    id: menu
    property var shell                  // the DockShell
    // Which pages are listed: function(page) that is true for those that are.
    property var listed: () => true
    // What the row of a page says beside its name, if anything.
    property var note: () => ""
    property string current: ""         // the page with a check
    signal chosen(string page)

    readonly property Component heading: MenuHeading { }
    readonly property Component row: ActionMenuItem {
        property string page
        property bool current
        text: Workspace.titleOf(page)
        iconName: current ? "check" : Workspace.iconOf(page)
        Accessible.name: text + (current ? ", current" : "") + (shortcutText ? ", " + shortcutText : "")
        onTriggered: menu.chosen(page)
    }
    function refresh() {
        while (count) removeItem(itemAt(0))
        for (const section of Workspace.sections) {
            const pages = section.pages.filter(listed)
            if (pages.length) addItem(heading.createObject(contentItem, { text: section.name }))
            for (const page of pages) addItem(row.createObject(contentItem, {
                page: page, shortcutText: note(page), current: page === current }))
        }
    }
    // The row of the page that is up is the one the keyboard starts from.
    onOpened: {
        for (let i = 0; i < count; ++i) if (current && itemAt(i).page === current) currentIndex = i
    }
}
