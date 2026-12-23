import QtQuick
import Quilt.Style as S
import Quilt.Controls as C
import QtQuick.Controls
import App
import "../../components/artwork"
import "../../components/controls"

// Details page driven by sidebarVM, which hands over metadata
// already formatted for display. It reports its own visibility to the backend
// so no database or file reads happen while it is closed.
Item {
    id: root
    readonly property S.ThemeInstance theme: S.ThemeScope.instance
    readonly property S.Part artworkShape: S.Part { name: "artwork"; kind: S.Part.Item; theme: S.ThemeScope.instance; showFace: false }

    // Raised by the Edit button. The window owns navigation to the editor.
    signal editRequested(int trackId)

    Binding {
        target: sidebarVM
        property: "active"
        value: root.visible
    }

    // Chrome, not background: a press on the panel must not drop the track
    // selection it is showing. Behind the panel's own
    // content. See the ambient catcher in main.qml.
    MouseArea {
        anchors.fill: parent
        // The mouse's Back and Forward are the window's.
        acceptedButtons: Qt.LeftButton | Qt.RightButton | Qt.MiddleButton
    }

    Flickable {
        id: flick
        maximumFlickVelocity: 6000
        flickDeceleration: 3000
        ScrollGesture { target: flick }
        anchors.fill: parent
        contentHeight: content.implicitHeight + theme.metrics.spacingLarge * 2
        clip: true
        boundsBehavior: Flickable.StopAtBounds

        ScrollBar.vertical: PaneScrollBar {}

        Column {
            id: content
            anchors.horizontalCenter: parent.horizontalCenter
            y: theme.metrics.spacingLarge
            width: Math.max(0, Math.min(920, parent.width - theme.metrics.spacingLarge * 2))
            spacing: theme.metrics.spacing

            // ------------------------------------------------ empty state
            Column {
                width: parent.width
                spacing: theme.metrics.spacingSmall
                visible: sidebarVM.mode === "empty"

                Item { width: 1; height: 40 }

                EmptyGlyph {
                    anchors.horizontalCenter: parent.horizontalCenter
                    name: "info"
                    size: 30
                }
                C.Label {
                    width: parent.width
                    horizontalAlignment: Text.AlignHCenter
                    text: "Select a track to see its details"
                    wrapMode: Text.WordWrap
                    textStyle: "meta"
                }
            }

            // ------------------------------------------ multiple selection
            Column {
                width: parent.width
                spacing: theme.metrics.spacingSmall
                visible: sidebarVM.mode === "multi"

                C.Label {
                    text: sidebarVM.selectionCount + " tracks selected"
                    color: theme.palette.text
                    textStyle: "subheading"
                    font.weight: Font.DemiBold
                }

                InfoRow { label: "Total time"; value: sidebarVM.combinedDuration }
                InfoRow { label: "Total size"; value: sidebarVM.combinedSize }
            }

            // ------------------------------------------------ single track
            Item {
                id: track
                width: parent.width
                readonly property bool wide: width >= 630
                implicitHeight: Math.max(cover.height, metadata.y + metadata.implicitHeight)
                visible: sidebarVM.mode === "single"

                CoverArt {
                    id: cover
                    x: track.wide ? 0 : (track.width - width) / 2
                    width: track.wide ? track.width * 0.39
                        : Math.min(track.width, Math.max(140, root.height * 0.4))
                    height: width
                    radius: artworkShape.style?.radius ?? theme.metrics.radius
                    tier: 512
                    hash: sidebarVM.coverHash
                    placeholderText: sidebarVM.title
                }

                Column {
                    id: metadata
                    x: track.wide ? cover.width + theme.metrics.spacingLarge * 1.5 : 0
                    y: track.wide ? 0 : cover.height + theme.metrics.spacing
                    width: track.width - x
                    spacing: theme.metrics.spacing

                    Column {
                        width: parent.width
                        spacing: 4

                        C.Label {
                            width: parent.width
                            text: sidebarVM.title
                            wrapMode: Text.WordWrap
                            maximumLineCount: 3
                            elide: Text.ElideRight
                            color: theme.palette.text
                            textStyle: track.wide ? "pageTitle" : "heading"
                            font.weight: Font.DemiBold
                        }
                        C.Label {
                            width: parent.width
                            text: sidebarVM.artists
                            wrapMode: Text.WordWrap
                            textStyle: "secondary"
                        }
                    }

                    // The panel's action row. Edit is always here — the panel only
                    // ever describes one track, so there is never a question of
                    // which one it means.
                    Flow {
                        width: parent.width
                        spacing: theme.metrics.spacingSmall

                        C.Button {
                            text: "Edit"
                            iconName: "edit"
                            flat: true
                            enabled: sidebarVM.trackId > 0
                            horizontalPadding: 12
                            implicitHeight: 32
                            onClicked: root.editRequested(sidebarVM.trackId)
                        }
                        // One per id an enabled plugin declares with a link, named
                        // the way that plugin names it. None with every plugin off:
                        // the ids are still on the track, and come back with it.
                        Repeater {
                            model: (sidebarVM.externalLinks || []).filter(function (link) {
                                return String(link.url || "") !== ""
                            })
                            delegate: C.Button {
                                required property var modelData
                                text: String(modelData.label || "")
                                iconName: "external"
                                flat: true
                                horizontalPadding: 12
                                implicitHeight: 32
                                onClicked: Qt.openUrlExternally(String(modelData.url))
                            }
                        }
                    }

                    Rectangle { width: parent.width; height: 1; color: theme.palette.border }

                    Column {
                        width: parent.width
                        spacing: 1

                        InfoRow { label: "Album";    value: sidebarVM.album }
                        InfoRow { label: "Released"; value: sidebarVM.releaseDate }
                        InfoRow { label: "Genres";   value: sidebarVM.genres }
                        InfoRow { label: "Key";      value: sidebarVM.key }
                        InfoRow { label: "Tempo";    value: sidebarVM.tempo }
                        InfoRow { label: "Length";   value: sidebarVM.duration }
                    }

                    Rectangle { width: parent.width; height: 1; color: theme.palette.border }

                    Column {
                        width: parent.width
                        spacing: 1

                        InfoRow { label: "Added";   value: sidebarVM.dateAdded }
                        InfoRow { label: "Size";    value: sidebarVM.fileSize }
                        InfoRow { label: "Local ID"; value: sidebarVM.localIdHex; mono: true }
                        InfoRow { label: "ISRC";    value: sidebarVM.isrc; mono: true }
                    }

                    C.Label {
                        width: parent.width
                        text: sidebarVM.copyright
                        visible: text !== ""
                        wrapMode: Text.WordWrap
                        color: theme.palette.textTertiary
                        textStyle: "fine"
                        lineHeight: 1.3
                    }
                }
            }
        }
    }
}
