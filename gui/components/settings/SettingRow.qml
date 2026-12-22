import QtQuick

// One setting: its name and its editor. Controls emit intent; the caller owns
// the value, so backend validation never breaks a QML binding.
//
// Fields come after their name, in a column of their own, so names and fields
// both line up and neither is far from the other. A switch comes before its
// name (`controlFirst`): switches are all one width, so there it is the switch
// that keeps the names in line. In a dialog a switch can sit at the far edge
// instead (`trailing`).
SettingItem {
    id: root
    property alias description: words.description
    property bool controlFirst: false
    property bool trailing: false
    property real labelWidth: 216
    property real controlWidth: 230
    property real rowPadding: 6
    readonly property bool stacked: !controlFirst && !trailing && width < labelWidth + gap + Math.min(controlWidth, 260)
    readonly property real gap: 16

    default property alias editor: control.data
    signal labelClicked()

    function focusEditor() {
        function focusFirst(item) {
            if (item.activeFocusOnTab && item.enabled && item.visible) {
                item.forceActiveFocus(Qt.TabFocusReason)
                return true
            }
            var children = item.children || []
            for (var i = 0; i < children.length; ++i)
                if (focusFirst(children[i])) return true
            return false
        }
        return focusFirst(control)
    }

    implicitWidth: 560
    implicitHeight: rowPadding * 2 + (stacked ? words.implicitHeight + 8 + control.implicitHeight
                                              : Math.max(words.implicitHeight, control.implicitHeight))
    opacity: enabled ? 1 : 0.5

    // Before the words, so that Tab gets to the setting and then its explanation.
    Item {
        id: control
        x: root.controlFirst || root.stacked ? 0 : root.trailing ? root.width - width : root.labelWidth + root.gap
        y: root.rowPadding + (root.stacked ? words.implicitHeight + 8
            : root.controlFirst || root.trailing ? Math.max(0, (words.implicitHeight - implicitHeight) / 2) : 0)
        width: Math.min(root.controlWidth, root.controlFirst || root.trailing || root.stacked
            ? root.width : root.width - root.labelWidth - root.gap)
        height: implicitHeight
        implicitHeight: childrenRect.height
    }
    SettingLabel {
        id: words
        setting: root
        x: root.controlFirst ? control.width + root.gap : 0
        // Beside something tall, the name goes with its first line.
        readonly property real line: Math.min(control.implicitHeight, theme.metrics.controlHeight)
        y: root.rowPadding + (root.stacked ? 0
            : root.controlFirst || root.trailing ? Math.max(0, (control.implicitHeight - implicitHeight) / 2)
            : Math.max(0, (line - labelItem.parent.height) / 2))
        width: Math.max(0, root.stacked ? root.width
            : root.controlFirst || root.trailing ? root.width - control.width - root.gap
            : root.labelWidth)
        TapHandler {
            enabled: root.controlFirst || root.trailing
            gesturePolicy: TapHandler.ReleaseWithinBounds
            onTapped: root.labelClicked()
        }
    }
}
