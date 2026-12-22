import QtQuick

// Says that a suggestion was seen, once it has been in sight for long enough to be
// read. `running` is whether it is in sight.
Timer {
    objectName: "homeSeen"
    required property string widget
    required property int suggested
    interval: 5000
    onTriggered: homeVM.markSeen(widget, suggested)
}
