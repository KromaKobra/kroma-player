import QtQuick
import Quilt.Style as S
import Quilt.Controls as C
import QtQuick.Controls
import "ImportSources.js" as Sources
import "../controls"

// The import control: one button for the common source, a chevron for the rest.
//
// Both the Library header and the Import header used to carry the same three
// buttons — files, folder, CSV — declared twice and taking up most of the
// action row between them. They were always one action with alternatives: each
// of the six only ever handed a `kind` string to the same place. This is that
// shape drawn honestly, and it is the same control on both pages, so the two
// can no longer drift apart.
//
// The sources themselves are not here. They are in ImportSources.js, which is
// what makes adding one an entry in a list rather than new QML in two views.
Item {
    id: root
    readonly property S.ThemeInstance theme: S.ThemeScope.instance

    // Both halves share availability and press feedback.
    property bool enabledAction: true
    // "filled" | "soft" | "ghost"
    property string variant: "soft"
    property int hPadding: 16
    // Wide enough for a 16px glyph to sit in without crowding the divider.
    property int arrowWidth: 30

    // The chosen source, by `kind`. One signal for both halves: the caller has
    // a single place to send a kind, which is all either page ever wanted.
    signal sourceChosen(string kind)

    // What this button offers. The catalog by default — which is the whole
    // point of it — but settable, so the control can be reused with a narrower
    // list without the list having to be global to do it.
    property var sources: Sources.sourcesFor(
        typeof pluginsVM !== "undefined" && pluginsVM ? pluginsVM.hasAudioSource : false,
        typeof pluginsVM !== "undefined" && pluginsVM ? pluginsVM.importSources : [])

    // The split the catalog documents: first entry is the half you can click
    // without reading anything, the rest are behind the chevron.
    readonly property var primary: sources[0]
    readonly property var alternates: sources.slice(1)

    implicitHeight: 36
    implicitWidth: label.implicitWidth + hPadding * 2 + arrowWidth

    readonly property real primaryWidth: width - arrowWidth

    // Each half clips the same full-width face so the centre seam stays square.
    component Half: S.Part {
        theme: root.theme
        kind: root.variant === "filled" ? S.Part.PrimaryButton : S.Part.Button
        flat: root.variant === "ghost"
        width: root.width
        height: root.height
    }

    opacity: enabledAction ? 1 : 0.5
    Behavior on opacity { NumberAnimation { duration: theme.motion.durationFast } }

    Item {
        id: surface
        anchors.fill: parent

        // Pressing either half dips the whole control. A button that is one
        // shape has to move as one, however many things you can click on it.
        scale: (primaryMouse.pressed || arrowMouse.pressed) && root.enabledAction
               ? 0.975 : 1.0
        Behavior on scale {
            NumberAnimation { duration: theme.motion.durationFast; easing.type: theme.motion.easing }
        }

        // Two halves of one shape.
        //
        // Each draws the *whole* rounded rectangle and shows only its own slice
        // through a rectangular clip. So the outer corners stay round, the
        // inner edges come out square, and the halves tint independently.
        //
        // Not two overlapping rounded rectangles, the usual trick: `soft` is a
        // translucent fill, and two of them would stack to a visibly darker
        // band wherever they met.
        Item {
            id: primaryHalf
            anchors.left: parent.left
            width: root.primaryWidth
            height: parent.height
            clip: true

            Half {
                id: primaryFace
                hovered: primaryMouse.containsMouse
            }
        }

        Item {
            id: arrowHalf
            anchors.right: parent.right
            width: root.arrowWidth
            height: parent.height
            clip: true

            Half {
                id: arrowFace
                x: -root.primaryWidth
                hovered: arrowMouse.containsMouse || sourceMenu.visible
            }
        }

        // The seam. Drawn over both halves so it reads as one control divided,
        // rather than two controls that happen to touch.
        Rectangle {
            anchors.right: arrowHalf.left
            anchors.verticalCenter: parent.verticalCenter
            width: 1
            height: parent.height - 10
            color: theme.palette.border
        }

        Row {
            id: label
            anchors.verticalCenter: parent.verticalCenter
            x: (root.primaryWidth - implicitWidth) / 2
            spacing: 8

            S.Icon {
                theme: S.ThemeScope.instance
                anchors.verticalCenter: parent.verticalCenter
                name: root.primary.icon
                size: 16
                color: primaryFace.ink
            }

            C.Label {
                anchors.verticalCenter: parent.verticalCenter
                text: root.primary.label
                color: primaryFace.ink
                textStyle: "bodyStrong"
            }
        }

        S.Icon {
            theme: S.ThemeScope.instance
            anchors.centerIn: arrowHalf
            name: "chevron-down"
            size: 16
            color: arrowFace.ink
        }
    }

    MouseArea {
        id: primaryMouse
        anchors.left: parent.left
        width: root.primaryWidth
        height: parent.height
        hoverEnabled: true
        enabled: root.enabledAction
        cursorShape: Qt.PointingHandCursor
        onClicked: root.sourceChosen(root.primary.kind)
    }

    MouseArea {
        id: arrowMouse
        anchors.right: parent.right
        width: root.arrowWidth
        height: parent.height
        hoverEnabled: true
        enabled: root.enabledAction
        cursorShape: Qt.PointingHandCursor
        onClicked: root.openMenu()
    }

    // Every other menu in the interface opens with a bare `popup()`, which
    // anchors to the cursor — right for something you reached by right-clicking
    // a row, wrong for a dropdown, which has to hang off the thing it belongs
    // to wherever you happened to click it.
    //
    // The menu is declared inside this item, so its parent is already this
    // item and x/y are measured from here; that is why this sets coordinates
    // and calls `open()` rather than going through `popup()` at all.
    function openMenu() {
        // The menu resolves its width on first open. Use its implicit size here.
        //
        // Right-aligned, and wider than the button, so it hangs left into the
        // page. Both headers sit hard against the window's right margin, where
        // a left-aligned menu would be the one that ran off the edge.
        sourceMenu.x = root.width - sourceMenu.implicitWidth
        sourceMenu.y = root.height + 4
        sourceMenu.open()
    }

    // Built with an Instantiator, not a Repeater: a Repeater inside a Menu
    // parents its items to the internal list instead of registering them as
    // entries, so they never appear (the same trap the track table's context
    // menu and the column header's visibility menu are built around).
    S.Menu {
        id: sourceMenu

        Instantiator {
            model: root.alternates
            onObjectAdded: function (index, object) {
                sourceMenu.insertItem(index, object)
            }
            onObjectRemoved: function (index, object) {
                sourceMenu.removeItem(object)
            }

            delegate: ActionMenuItem {
                required property var modelData
                text: modelData.label
                iconName: modelData.icon
                iconSource: modelData.iconUrl || ""
                onTriggered: root.sourceChosen(modelData.kind)
            }
        }
    }
}
