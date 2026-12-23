import QtQuick
import Quilt.Controls as C
import Quilt.Style as S

// What is drawn over the panels while a heading or a sidebar entry is dragged: where it
// will land, and an icon on each side of the window for a panel along all of it. Also
// where a page would open, while its sidebar entry is rested on.
//
// Quilt draws guides like these, but only for its own drag, which has no swapping and
// cannot start in the sidebar. These have its shapes, places and timing. DockShell
// decides what they are about, and nothing is worked out here.
Item {
    id: guides
    readonly property S.ThemeInstance theme: S.ThemeScope.instance
    required property var shell
    required property var space          // the PanelSpace of the window it is in

    component Glide: NumberAnimation {
        duration: guides.theme.motion.durationFast
        easing.type: guides.theme.motion.easing
    }

    // Comes up where it belongs, glides from there to the next place, and goes out where
    // it was, still saying the same.
    component Marker: Item {
        id: marker
        property var at: null           // {rect, label, fits}, or null for none
        property alias flat: face.flat  // the outline alone
        property var shown: ({ rect: Qt.rect(0, 0, 0, 0), label: "", fits: true })
        readonly property string label: shown.label

        onAtChanged: {
            if (!at) return
            glide.enabled = opacity > 0
            shown = at
        }
        x: shown.rect.x; y: shown.rect.y
        width: shown.rect.width; height: shown.rect.height
        opacity: at ? 1 : 0
        visible: opacity > 0
        Behavior on opacity { Glide { } }
        Behavior on x { id: glide; Glide { } }
        Behavior on y { enabled: glide.enabled; Glide { } }
        Behavior on width { enabled: glide.enabled; Glide { } }
        Behavior on height { enabled: glide.enabled; Glide { } }

        S.Part {
            id: face
            objectName: "face"
            // Panels are square and touch. Clear of their corners, round ones look right.
            anchors.fill: parent
            anchors.margins: guides.theme.metrics.spacingTiny
            kind: S.Part.DropIndicator
            theme: guides.theme
            radius: guides.theme.metrics.radius
            enabled: marker.shown.fits !== false
        }
        Rectangle {
            // There may be anything under the words, so they have a ground of their own.
            // Above the middle, where the pointer and the icons are not over them.
            anchors.centerIn: parent
            anchors.verticalCenterOffset: -guides.shell.style.dropIndicatorSize
            width: words.width + 2 * guides.theme.metrics.spacing
            height: words.height + guides.theme.metrics.spacing
            radius: height / 2
            color: guides.theme.palette.canvas
            border.color: guides.theme.palette.border
            C.Label {
                id: words
                anchors.centerIn: parent
                // As wide as there will be room for, so they do not change on the way.
                width: Math.min(implicitWidth, marker.shown.rect.width - 4 * guides.theme.metrics.spacing)
                elide: Text.ElideRight
                text: marker.label
                textStyle: "body"
            }
        }
    }

    component FullEdge: Rectangle {
        id: icon
        required property string side
        readonly property var at: guides.space.fullEdges[side]
        readonly property var spot: guides.space.drop?.fits ? guides.space.drop.spot : null
        readonly property bool lit: spot?.kind === "edge" && spot.side === side
        readonly property bool upright: guides.space.across(side)
        objectName: "fullEdge-" + side
        x: Math.round(at.x); y: Math.round(at.y)
        width: at.width; height: at.height
        radius: guides.theme.metrics.controlRadius * 1.5
        color: lit ? guides.theme.palette.accent : guides.theme.palette.surface
        border.color: lit ? guides.theme.palette.accent : guides.theme.palette.border
        opacity: guides.space.placing ? 1 : 0
        visible: opacity > 0
        Behavior on opacity { Glide { } }
        Behavior on color { ColorAnimation { duration: guides.theme.motion.durationFast } }

        // The panel it would make.
        Rectangle {
            readonly property real inset: 7
            x: icon.side === "right" ? icon.width - inset - width : inset
            y: icon.side === "bottom" ? icon.height - inset - height : inset
            width: icon.upright ? icon.width * .3 : icon.width - 2 * inset
            height: icon.upright ? icon.height - 2 * inset : icon.height * .3
            radius: guides.theme.metrics.controlRadius / 2
            color: icon.lit ? guides.theme.palette.accentInk : guides.theme.palette.accent
        }
    }

    Marker { objectName: "openPreview"; at: guides.space.hint; flat: true }
    Marker { objectName: "dropPreview"; at: guides.space.drop }
    FullEdge { side: "left" }
    FullEdge { side: "right" }
    FullEdge { side: "top" }
    FullEdge { side: "bottom" }
}
