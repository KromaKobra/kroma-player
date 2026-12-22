import QtQuick
import QtQuick.Controls
import Quilt.Style as S

import App
// One tab of the Settings page: the scroll surface its sections sit on, and the
// glide that carries it on and off screen.
//
// Every tab is the same shape — a column of sections capped at a readable
// width — so the shape is written once here and each tab file declares only
// what is in it. Anything declared inside a SettingsPane lands in that column,
// visual or not, which is what lets a tab keep its own menus and dialogs beside
// the controls that open them.
Item {
    id: root
    readonly property S.ThemeInstance theme: S.ThemeScope.instance

    // Which tab this is, and which one is up. `index < currentIndex` is the
    // whole of the direction logic: a tab to the left of the current one waits
    // off the left edge and one to the right waits off the right, so moving to
    // a higher index brings the new page in from the right and takes the old
    // one out to the left without anything having to remember which way the
    // last move went. It is still right when the tab was restored from
    // preferences rather than clicked.
    property int index: 0
    property int currentIndex: 0
    readonly property bool current: index === currentIndex

    // True while the Settings page itself is up. Combined with `current` below
    // so each tab can hang its own backend refresh off being looked at —
    // opening Settings no longer probes audio devices nobody asked about.
    property bool viewActive: false
    readonly property bool active: viewActive && current

    // The space either side of the sections.
    property real margin: theme.metrics.spacingHuge

    // The parent owns the Toast, for the reason ExportDialog gives: a page that
    // slides off screen has nowhere sensible to put one, and a message raised
    // on the tab you just left should not leave with it.
    signal notify(string message, bool isError)

    default property alias content: sections.data

    // Short, not a screen's width. A full-width slide at theme.motion.duration across a
    // thousand-pixel page is around five thousand pixels a second, which reads
    // as a flinch rather than a movement — and the direction, which is the only
    // thing the gesture has to say, is lost in the blur. A hint of offset under
    // a cross-fade is what the eye actually reads it from. One page margin.
    property real slide: S.Theme.reduceMotion ? 0 : 12

    // ------------------------------------------------------------------ search

    // The name of the tab. A search puts it above what it found here; the rest of
    // the time the navigation is already saying it.
    property string title: ""

    // While there is a search, the place among the results this tab's sections are
    // in. They are moved there and not copied, so a result is the setting: it can
    // be changed where it was found, and everything bound to it goes on working.
    //
    // To leave a tab out of the results, hide that place and not the sections. A
    // column that was hidden itself can come back and never be drawn again.
    property Item results: null
    property var searchResult: null

    // Sections or settings came or went, as when a plugin is installed. A search
    // that is up has to be asked again.
    signal contentsChanged()

    // This tab as SettingsSearch.js reads it. `item` is who gets the answer.
    function searchTree() {
        function under(item) {
            var found = []
            for (var i = 0; i < item.children.length; ++i) {
                var child = item.children[i]
                if (child.searchable !== true)
                    found = found.concat(under(child))
                else if (child.available)
                    found.push({ item: child, label: child.label, keywords: child.keywords,
                                 info: child.info, children: under(child) })
                else
                    root.forget(child)
            }
            return found
        }
        return { item: root, label: title, keywords: "", info: "", children: under(sections) }
    }

    // Take back the last search's answer from `item` and everything in it,
    // whether or not it still applies.
    function forget(item) {
        if (item.searchable === true) item.searchResult = null
        for (var i = 0; i < item.children.length; ++i) forget(item.children[i])
    }
    // Everything is shown and laid out again before the tab gets it back. Settings
    // the search hid would otherwise be missing from its height for a moment, and
    // it would scroll to fit.
    function endSearch() {
        searchResult = null
        forget(sections)
        layOut(column)
        results = null
    }
    // Innermost first, so that each column adds up finished heights.
    function layOut(item) {
        for (var i = 0; i < item.children.length; ++i) layOut(item.children[i])
        if (item.forceLayout) item.forceLayout()
    }

    // Focus the first editor a search left here.
    function focusFirst() {
        function within(item) {
            if (!item.visible) return false
            if (item.focusEditor && item.focusEditor()) return true
            for (var i = 0; i < item.children.length; ++i)
                if (within(item.children[i])) return true
            return false
        }
        return within(sections)
    }

    x: current ? 0 : (index < currentIndex ? -slide : slide)
    opacity: current ? 1 : 0
    visible: opacity > 0

    // `current` has already flipped by the time a Behavior it triggered runs,
    // so the travel knows which half of the move it is: arriving decelerates,
    // leaving accelerates, the rule the rest of the package follows.
    Behavior on x {
        NumberAnimation {
            duration: theme.motion.duration
            easing.type: root.current ? theme.motion.easing : Easing.InCubic
        }
    }

    // The fade, by contrast, is symmetric and unshaped — the same bare
    // `duration` main.qml uses to cross-fade the views. It has to be: two pages
    // whose opacities do not sum to one are both half-there at once, and the
    // overlap reads as a smear rather than as one page replacing another. Eased
    // or given different durations per direction, that is exactly what happens.
    // Quicker than the travel, so the arriving page is solid well before it
    // finishes moving.
    Behavior on opacity { NumberAnimation { duration: theme.motion.durationFast } }

    Flickable {
        id: flick
        maximumFlickVelocity: 6000
        flickDeceleration: 3000
        ScrollGesture { target: flick }
        anchors.fill: parent
        clip: true
        boundsBehavior: Flickable.StopAtBounds

        // Held while the sections are away in the results, so the tab is where it
        // was scrolled to when they come back.
        Binding on contentHeight {
            when: root.results === null
            value: column.implicitHeight + theme.metrics.spacingHuge
            restoreMode: Binding.RestoreNone
        }

        ScrollBar.vertical: PaneScrollBar {}

        Column {
            id: column
            parent: root.results ?? flick.contentItem
            x: root.results ? 0 : root.margin
            width: Math.min((parent?.width ?? 0) - x * 2, 720)
            spacing: theme.metrics.spacingTiny

            MarkedLabel {
                width: parent.width
                visible: root.results !== null
                plain: root.title
                ranges: root.searchResult ? root.searchResult.label : []
                color: theme.palette.accent
                textStyle: "bodyStrong"
            }
            Column {
                id: sections
                width: parent.width
                spacing: theme.metrics.spacingLarge
            }
        }
    }

    // Keep input on the current tab throughout the cross-fade.
    enabled: current
}
