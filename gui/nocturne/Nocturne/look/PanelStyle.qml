pragma ComponentBehavior: Bound

import QtQuick
import Quilt.Style as S

S.PartStyle {
    id: style
    required property S.Look look

    radius: 0
    rest.fill: "transparent"
    property bool useSidebar: look.sidebar
    painter: useSidebar ? sidebarMaterial : null
    readonly property Component sidebarMaterial: SidebarSurface { look: style.look; z: -1 }
}
