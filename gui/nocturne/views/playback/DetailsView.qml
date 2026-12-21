import QtQuick
import QtQuick.Controls
import Nocturne
import App
import "../../components/artwork"
import "../../components/controls"

// Details page driven by sidebarVM, which hands over metadata
// already formatted for display. It reports its own visibility to the backend
// so no database or file reads happen while it is closed.
Item {
    id: root

    // Raised by the Edit button. The window owns navigation to the editor.
    signal editRequested(int trackId)

    Binding {
        target: typeof sidebarVM !== "undefined" ? sidebarVM : null
        property: "active"
        value: root.visible
    }

    // Chrome, not background: a press on the panel must not drop the track
    // selection it is showing. Behind the panel's own
    // content. See the ambient catcher in main.qml.
    MouseArea {
        anchors.fill: parent
        acceptedButtons: Qt.AllButtons
    }

    Flickable {
        id: flick
        maximumFlickVelocity: 6000
        flickDeceleration: 3000
        ScrollGesture { target: flick }
        anchors.fill: parent
        contentHeight: content.implicitHeight + Theme.gapLg * 2
        clip: true
        boundsBehavior: Flickable.StopAtBounds

        ScrollBar.vertical: EdgeScrollBar {}

        Column {
            id: content
            anchors.horizontalCenter: parent.horizontalCenter
            y: Theme.gapLg
            width: Math.max(0, Math.min(920, parent.width - Theme.gapLg * 2))
            spacing: Theme.gap

            // ------------------------------------------------ empty state
            Column {
                width: parent.width
                spacing: Theme.gapSm
                visible: sidebarVM.mode === "empty"

                Item { width: 1; height: 40 }

                Icon {
                    anchors.horizontalCenter: parent.horizontalCenter
                    name: "info"
                    size: 30
                    color: Theme.alpha(Theme.text, 0.18)
                }
                Text {
                    width: parent.width
                    horizontalAlignment: Text.AlignHCenter
                    text: "Select a track to see its details"
                    wrapMode: Text.WordWrap
                    color: Theme.faint
                    font.family: Theme.fontFamily
                    font.pixelSize: Theme.fzSmall
                }
            }

            // ------------------------------------------ multiple selection
            Column {
                width: parent.width
                spacing: Theme.gapSm
                visible: sidebarVM.mode === "multi"

                Text {
                    text: sidebarVM.selectionCount + " tracks selected"
                    color: Theme.text
                    font.family: Theme.displayFamily
                    font.pixelSize: Theme.fzMed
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
                    radius: Theme.radiusLg
                    tier: 512
                    hash: sidebarVM.coverHash
                    placeholderText: sidebarVM.title
                }

                Column {
                    id: metadata
                    x: track.wide ? cover.width + Theme.gapLg * 1.5 : 0
                    y: track.wide ? 0 : cover.height + Theme.gap
                    width: track.width - x
                    spacing: Theme.gap

                    Column {
                        width: parent.width
                        spacing: 4

                        Text {
                            width: parent.width
                            text: sidebarVM.title
                            wrapMode: Text.WordWrap
                            maximumLineCount: 3
                            elide: Text.ElideRight
                            color: Theme.text
                            font.family: Theme.displayFamily
                            font.pixelSize: track.wide ? Theme.fzTitle : Theme.fzLarge
                            font.weight: Font.DemiBold
                        }
                        Text {
                            width: parent.width
                            text: sidebarVM.artists
                            wrapMode: Text.WordWrap
                            color: Theme.dim
                            font.family: Theme.fontFamily
                            font.pixelSize: Theme.fzBody
                        }
                    }

                    // The panel's action row. Edit is always here — the panel only
                    // ever describes one track, so there is never a question of
                    // which one it means.
                    Flow {
                        width: parent.width
                        spacing: Theme.gapSm

                        AppButton {
                            text: "Edit"
                            iconName: "edit"
                            variant: "ghost"
                            enabledAction: sidebarVM.trackId > 0
                            fontSize: Theme.fzSmall
                            hPadding: 12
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
                            delegate: AppButton {
                                required property var modelData
                                text: String(modelData.label || "")
                                iconName: "external"
                                variant: "ghost"
                                fontSize: Theme.fzSmall
                                hPadding: 12
                                implicitHeight: 32
                                onClicked: Qt.openUrlExternally(String(modelData.url))
                            }
                        }
                    }

                    Rectangle { width: parent.width; height: 1; color: Theme.line }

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

                    Rectangle { width: parent.width; height: 1; color: Theme.line }

                    Column {
                        width: parent.width
                        spacing: 1

                        InfoRow { label: "Added";   value: sidebarVM.dateAdded }
                        InfoRow { label: "Size";    value: sidebarVM.fileSize }
                        InfoRow { label: "Local ID"; value: sidebarVM.localIdHex; mono: true }
                        InfoRow { label: "ISRC";    value: sidebarVM.isrc; mono: true }
                    }

                    Text {
                        width: parent.width
                        text: sidebarVM.copyright
                        visible: text !== ""
                        wrapMode: Text.WordWrap
                        color: Theme.faint
                        font.family: Theme.fontFamily
                        font.pixelSize: Theme.fzTiny
                        lineHeight: 1.3
                    }
                }
            }
        }
    }
}
