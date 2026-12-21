pragma Singleton

import QtQuick
import Nocturne
import App
import Quilt.Style as S

// Makes Nocturne the theme Quilt draws with. Give a window's DockArea the page
// theme; nothing else in the interface needs to know Quilt has one.
//
//     Q.DockArea {
//         S.ThemeScope.spec: QuiltBridge.page
//         Q.DockPanel { panelId: "main" }
//         Q.DockPanel { panelId: "details"; S.ThemeScope.spec: QuiltBridge.sidebar }
//     }
//
// One way only. S.Theme is written here and nowhere else, and nothing reads a
// preference back from it, so App's singletons stay the only store.
//
// A singleton because Quilt's controls read their spec until they are gone: one
// owned by the window can be destroyed before them, and closing then crashes.
//
// Import Quilt's modules under a name (Q, S, C): they have a Theme, an Icon, a
// Menu and a ToolTip of their own.
QtObject {
    id: root

    // Panels are clear over the backdrop. Give a panel `sidebar` to draw it, its
    // tab strip included, in the sidebars' material wherever it is docked.
    readonly property S.ThemeSpec page: NocturneSpec { }
    readonly property S.ThemeSpec shell: NocturneSpec { windowDividers: true }
    readonly property S.ThemeSpec sidebar: NocturneSpec { sidebar: true }

    readonly property list<QtObject> _bindings: [
        Binding { target: S.Theme; property: "spec"; value: root.page },
        Binding { target: S.Theme; property: "reduceMotion"; value: Appearance.reducedMotion },
        Binding { target: S.Theme; property: "toolTipDelay"; value: Theme.tooltipDelay }
    ]
}
