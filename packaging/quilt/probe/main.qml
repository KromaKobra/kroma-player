import QtQuick
import Quilt
import Quilt.Style as S
import Quilt.Controls as C
import Quilt.Params as P

Window {
    width: 900
    height: 480
    visible: true

    P.Parameter { id: caption; name: "Probe" }
    S.ThemeSpec {
        id: spec
        name: "Probe"
        light: S.Colors { accent: "#288672" }
        look: Component {
            S.Look {
                button: S.PartStyle { rest { fill: "#288672"; ink: "white" } }
            }
        }
    }

    DockArea {
        id: dock
        // This probe shares an engine with the active GUI. Keep its theme local.
        S.ThemeScope.spec: spec
        anchors.fill: parent
        DockPanel {
            panelId: "main"
            title: "Main"
            C.Button { id: button; anchors.centerIn: parent; text: caption.label }
        }
        DockPanel { panelId: "nav"; title: "Navigation"; area: Dock.Left }
        DockPanel { panelId: "details"; title: "Details"; area: Dock.Right }
    }

    property string result: ""
    function check() {
        if (!Qt.colorEqual(button.S.ThemeScope.instance.palette.accent, "#288672") || !button.visible || button.width <= 0)
            return
        const before = JSON.stringify(dock.saveLayout())
        dock.closePanel("details")
        if (dock.panelCount !== 2 || dock.saveLayout().closed.indexOf("details") < 0)
            return
        if (dock.restoreLayout(before) && dock.panelCount === 3
                && JSON.stringify(dock.saveLayout()) === before)
            result = before
    }
}
