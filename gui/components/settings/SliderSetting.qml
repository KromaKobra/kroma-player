import QtQuick
import Quilt.Controls as C

SettingRow {
    id: root
    property real value: 0
    property real minimum: 0
    property real maximum: 100
    property real step: 1
    // With one, `value` stays on the steps but for while Ctrl is held: then a drag
    // moves by this much, and an arrow key by a tenth of a step.
    property real fineStep: 0
    property int decimals: 0
    property string suffix: ""
    signal committed(real value)
    controlWidth: 320
    Item {
        width: parent.width
        height: theme.metrics.controlHeight
        C.Slider {
            id: slider
            width: parent.width - amount.width - root.gap
            height: parent.height
            from: root.minimum
            to: root.maximum
            readonly property bool fine: root.fineStep > 0 && pointer.active
                                         && (pointer.point.modifiers & Qt.ControlModifier)
            stepSize: fine ? root.fineStep : root.step
            value: root.value
            Accessible.name: root.label
            Accessible.description: root.info || root.description
            onEdited: value => root.committed(landing(value))
            // An arrow key moves by a whole step from wherever the value is.
            function landing(value: real): real {
                if (!root.fineStep || fine || Math.abs(value - root.value) < root.step * 0.99)
                    return value
                const steps = Math.round((value - root.minimum) / root.step)
                return Math.max(root.minimum, Math.min(root.maximum, root.minimum + steps * root.step))
            }
            // In front, so it knows about Ctrl before the slider moves.
            Item {
                anchors.fill: parent
                PointHandler { id: pointer }
            }
        }
        C.Label {
            id: amount
            anchors.right: parent.right
            anchors.verticalCenter: parent.verticalCenter
            width: 64
            text: (slider.value > 0 && root.minimum < 0 ? "+" : "") + slider.value.toFixed(root.decimals) + root.suffix
            font.features: ({ "tnum": 1 })
            textStyle: "secondary"
        }
    }
}
