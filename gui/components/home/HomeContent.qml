import QtQuick
import Quilt.Style as S

// What is inside a widget of Home, one thing under the other. HomeWidget draws the
// card around it, with the title and, beside that, `actions`.
Column {
    readonly property S.ThemeInstance theme: S.ThemeScope.instance
    property string widget: ""              // the name of the widget it is in
    property Component actions: null
    spacing: theme.metrics.spacingSmall

    // What of it can be seen, from its own top. `watched` is whether somebody could.
    property bool watched: false
    property real sightTop: 0
    property real sightBottom: 0
    function inSight(y) { return watched && y >= sightTop && y <= sightBottom }
}
