import QtQuick
import Quilt.Controls as C
import "../dialogs"
import "../statistics"

// The widgets that are not on Home, to be added, and the way back to how it came.
StatsCard {
    id: root
    signal emptied()     // there is nothing in it any more for the keyboard to be at

    title: "Add a widget"
    note: homeVM.widgets.addable.length > 0 ? "It goes to the end, and can be moved from there." : "All of them are on Home."

    function _add(at, keyed) {
        homeVM.widgets.add(homeVM.widgets.addable[at].name)
        // The buttons are new now. The next widget is where this one was.
        if (keyed) (choices.itemAt(Math.min(at, choices.count - 1)) ?? reset).forceActiveFocus(Qt.TabFocusReason)
    }

    Grid {
        id: grid
        width: parent.width
        visible: choices.count > 0
        columns: Math.max(1, Math.floor((width + columnSpacing) / 250))
        columnSpacing: theme.metrics.spacingSmall
        rowSpacing: theme.metrics.spacingSmall
        Repeater {
            id: choices
            model: homeVM.widgets.addable.length
            C.Button {
                id: choice
                required property int index
                readonly property var one: homeVM.widgets.addable[index] ?? ({ name: "", title: "", about: "" })
                objectName: "homeAdd_" + one.name
                width: Math.floor((grid.width - (grid.columns - 1) * grid.columnSpacing) / grid.columns)
                implicitHeight: 54
                Accessible.name: "Add " + one.title
                Accessible.description: one.about
                onClicked: root._add(index, visualFocus)
                contentItem: Item {
                    C.Label {
                        id: plus
                        anchors.verticalCenter: parent.verticalCenter
                        text: "+"
                        textStyle: "heading"
                    }
                    Column {
                        anchors.left: plus.right; anchors.leftMargin: 10
                        anchors.right: parent.right
                        anchors.verticalCenter: parent.verticalCenter
                        C.Label { width: parent.width; text: choice.one.title; elide: Text.ElideRight; textStyle: "body" }
                        C.Label { width: parent.width; text: choice.one.about; elide: Text.ElideRight; textStyle: "fine" }
                    }
                }
            }
        }
    }
    C.Button {
        id: reset
        objectName: "homeReset"
        text: "Reset to default"
        enabled: homeVM.widgets.arrangedByHand
        onClicked: confirm.open()
    }
    ConfirmDialog {
        id: confirm
        objectName: "homeResetDialog"
        title: "Reset Home?"
        body: "The widgets go back to the ones Home comes with, in their order and size. Your listening history is not touched."
        confirmText: "Reset"
        onConfirmed: homeVM.widgets.reset()
        onClosed: if (!reset.enabled) root.emptied()
    }
}
