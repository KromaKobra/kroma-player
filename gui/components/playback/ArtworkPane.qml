import QtQuick
import Quilt.Style as S
import Quilt.Controls as C
import QtQuick.Effects
import "../artwork"
import "../controls"
import "../dialogs"

// The playing track's sleeve, its name, and what can be done with it.
Item {
    id: root
    readonly property S.ThemeInstance theme: S.ThemeScope.instance
    readonly property S.Part largeArtworkShape: S.Part { name: "largeArtwork"; kind: S.Part.Item; theme: S.ThemeScope.instance; showFace: false }

    property string coverHash: playerVM.current_track_cover_hash
    // Where the column ends, for whatever sits beneath it.
    readonly property real contentBottom: artColumn.y + artColumn.height

    signal detailsRequested()

    Column {
        id: artColumn
        anchors.centerIn: parent
        width: parent.width
        spacing: theme.metrics.spacingLarge

        Item {
            // Square, so whichever of the three limits binds first
            // wins: the column's width, its height less the 224px the
            // title/artist block, the button row and the focus handle
            // below need, or the ceiling. That 224 is a constant rather
            // than a measurement on purpose — measuring the siblings
            // would make the column's height depend on the art's, which
            // depends on the column's height.
            //
            // It was 190 before the handle: a gapXl more, which is what
            // keeps the handle inside the half at the window's minimum
            // height with a one-line title. Unconditional, so the
            // artwork never resizes for a reason nobody can see.
            //
            // 800 is the backend's ORIGINAL_SIZE: the master embedded
            // in the file is encoded at that edge, so there is no more
            // artwork above this size to show and growing further only
            // stretches what there is.
            width: Math.min(parent.width, root.height - 224, 800)
            height: width
            anchors.horizontalCenter: parent.horizontalCenter

            // Accent-tinted glow pooling under the sleeve. The blur is
            // allowed to bleed past its own bounds (autoPadding), which
            // is what turns a plain rounded rect into a halo.
            Item {
                id: glowLayer
                // Slightly larger than the sleeve and pushed down, so the
                // halo pools below it instead of hiding behind it.
                width: parent.width * 1.04
                height: parent.height * 1.04
                anchors.horizontalCenter: parent.horizontalCenter
                y: parent.height * 0.05

                Rectangle {
                    id: glowSource
                    anchors.fill: parent
                    radius: largeArtworkShape.style?.radius ?? theme.metrics.radius
                    visible: false
                    gradient: Gradient {
                        orientation: Gradient.Horizontal
                        GradientStop { position: 0.0; color: theme.palette.accent }
                        GradientStop { position: 1.0; color: theme.palette.accent2 }
                    }
                }

                MultiEffect {
                    anchors.fill: parent
                    source: glowSource
                    blurEnabled: true
                    blur: 1.0
                    blurMax: 64
                    blurMultiplier: 1.6
                    opacity: 0.55
                }
            }

            CoverArt {
                anchors.fill: parent
                radius: largeArtworkShape.style?.radius ?? theme.metrics.radius
                tier: 512
                hash: root.coverHash
                placeholderText: playerVM.current_track_title
            }
        }

        Column {
            width: parent.width
            spacing: 6

            C.Label {
                width: parent.width
                text: playerVM.current_track_title
                horizontalAlignment: Text.AlignHCenter
                wrapMode: Text.WordWrap
                maximumLineCount: 2
                elide: Text.ElideRight
                color: theme.palette.text
                textStyle: "pageTitle"
                font.weight: Font.DemiBold
                font.letterSpacing: -0.4
            }

            C.Label {
                width: parent.width
                text: playerVM.current_track_artist
                horizontalAlignment: Text.AlignHCenter
                wrapMode: Text.WordWrap
                maximumLineCount: 2
                elide: Text.ElideRight
                color: theme.palette.textSecondary
                textStyle: "subheading"
            }
        }

        Row {
            anchors.horizontalCenter: parent.horizontalCenter
            spacing: theme.metrics.spacingSmall

            C.Button {
                text: root.width < 260 ? "" : "Add to playlist"
                Accessible.name: "Add to playlist"
                S.Tip { text: "Add to playlist"; shown: !parent.text && parent.hovered }
                iconName: "playlist"
                onClicked: addDialog.openFor([playerVM.current_track_id])
            }

            C.Button {
                text: root.width < 260 ? "" : "Details"
                Accessible.name: "Details"
                S.Tip { text: "Details"; shown: !parent.text && parent.hovered }
                iconName: "info"
                flat: true
                // Nothing is selected on this page, so the panel already
                // falls back to the playing track — opening it is the
                // whole action. Pinning the selection to the current id
                // instead would freeze the panel on this track once
                // playback moved on.
                onClicked: root.detailsRequested()
            }
        }
    }

    AddToPlaylistDialog {
        id: addDialog
        // Follow the pane's current window, even after reparenting.
        parent: root.Window.contentItem
        width: Math.min(400, parent ? parent.width : 400)
    }
}
