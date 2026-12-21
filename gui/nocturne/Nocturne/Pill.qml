import Quilt.Controls as C

C.SegmentedButton {
    property var options: []
    model: options
    value: options[0]
}
