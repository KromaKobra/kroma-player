import QtQuick
import Quilt.Style as S
import Quilt.Controls as C
import App
import "../artwork"

// Persistent transport. Three zones: what is playing, how to control it, and
// backing track and volume controls.
S.Part {
    id: root
    name: "playerBar"
    kind: S.Part.Panel
    theme: S.ThemeScope.instance

    signal artworkClicked()

    // The backing-track toggle reports upward like everything else here — this
    // bar never reaches into the window itself.
    signal backingToggled()
    signal backingGenerateRequested()

    implicitHeight: 86

    // Scrubbing shows the dragged time rather than the playing time.
    property real scrubPreview: -1
    readonly property real shownPosition: scrubPreview >= 0 ? scrubPreview : playerVM.position

    // Chrome, not background: a press that misses a control here must not drop
    // the track selection. First child, so it is behind every control in the
    // bar and only ever sees what they did not want. See the ambient catcher in
    // main.qml.
    MouseArea {
        anchors.fill: parent
        // The mouse's Back and Forward are the window's.
        acceptedButtons: Qt.LeftButton | Qt.RightButton | Qt.MiddleButton
    }

    Rectangle {
        anchors.top: parent.top
        anchors.left: parent.left
        anchors.right: parent.right
        height: 1
        color: theme.palette.border
    }

    // ------------------------------------------------------------ now playing

    Item {
        id: nowPlaying
        anchors.left: parent.left
        anchors.leftMargin: theme.metrics.spacingLarge
        anchors.verticalCenter: parent.verticalCenter
        width: Math.max(180, Math.min(320, root.width * 0.26))
        height: 56

        CoverArt {
            id: barArt
            width: 56
            height: 56
            radius: theme.metrics.controlRadius
            tier: 128
            anchors.verticalCenter: parent.verticalCenter
            hash: playerVM.current_track_cover_hash
            placeholderText: playerVM.has_current_track ? playerVM.current_track_title : ""

            MouseArea {
                anchors.fill: parent
                hoverEnabled: true
                cursorShape: Qt.PointingHandCursor
                onClicked: root.artworkClicked()

                S.Part {
                    name: "imageScrim"
                    kind: S.Part.Item
                    theme: S.ThemeScope.instance
                    anchors.fill: parent

                    opacity: parent.containsMouse ? 1 : 0
                    visible: opacity > 0
                    Behavior on opacity { NumberAnimation { duration: theme.motion.durationFast } }

                    S.Icon {
                        theme: S.ThemeScope.instance
                        anchors.centerIn: parent
                        name: "chevron-down"
                        size: 18
                        color: parent.ink
                        rotation: 180
                    }
                }
            }
        }

        Column {
            anchors.left: barArt.right
            anchors.leftMargin: theme.metrics.spacing
            anchors.right: heart.visible ? heart.left : parent.right
            anchors.rightMargin: heart.visible ? theme.metrics.spacingTiny : 0
            anchors.verticalCenter: parent.verticalCenter
            spacing: 3

            C.Label {
                width: parent.width
                text: playerVM.has_current_track ? playerVM.current_track_title : "Nothing playing"
                elide: Text.ElideRight
                color: playerVM.has_current_track ? theme.palette.text : theme.palette.textTertiary
                textStyle: "bodyStrong"
            }

            C.Label {
                width: parent.width
                text: playerVM.has_current_track ? playerVM.current_track_artist : ""
                visible: text !== ""
                elide: Text.ElideRight
                textStyle: "caption"
            }
            C.Label {
                objectName: "privateSessionIndicator"
                text: "Private session"
                visible: activityVM.privateSession
                color: theme.palette.accent
                textStyle: "fine"
                Accessible.name: "Private listening session. History is not being recorded."
            }
        }

        // Filled or not says it, because the accent can be too faint to.
        TransportButton {
            id: heart
            objectName: "favoriteButton"
            anchors.right: parent.right
            implicitWidth: 32
            visible: playerVM.has_current_track
            checked: feedbackVM.currentFavorite
            iconName: checked ? "heart-filled" : "heart"
            tip: checked ? "Remove from favorites" : "Add to favorites"
            onClicked: feedbackVM.toggleCurrentFavorite()
        }
    }

    // -------------------------------------------------------------- transport

    // Tab reaches these buttons and a click does not. A click that took the
    // keyboard out of the page would leave Space pressing the button again
    // instead of pausing, and the other transport keys doing nothing.
    component TransportButton: C.IconButton {
        styleName: "transportButton"
        anchors.verticalCenter: parent.verticalCenter
        implicitWidth: 34
        implicitHeight: implicitWidth
        focusPolicy: Qt.TabFocus
    }

    // A raised one. The face, its rim and the icon shrink while it is pressed.
    // The button keeps its size: if it shrank too, a press at its edge would
    // end outside it and not count.
    component DomeButton: TransportButton {
        id: dome
        styleName: "playerKey"
        property real sink: down ? 0.96 : 1
        Behavior on sink {
            NumberAnimation { duration: theme.motion.durationFast; easing.type: Easing.OutBack }
        }
        Binding { target: dome.background; property: "scale"; value: dome.sink }
        Binding { target: dome.contentItem; property: "scale"; value: dome.sink }
    }

    // One that stays on. The accent comes from the cover, so there are covers
    // it is too faint to tell apart on: the dot says it as well.
    component ModeButton: TransportButton {
        id: mode

        Rectangle {
            objectName: "modeDot"
            visible: mode.checked
            anchors.horizontalCenter: parent.horizontalCenter
            anchors.bottom: parent.bottom
            anchors.bottomMargin: 3
            width: 4
            height: 4
            radius: 2
            color: theme.palette.accent
        }
    }

    Item {
        id: centre
        anchors.horizontalCenter: parent.horizontalCenter
        anchors.verticalCenter: parent.verticalCenter
        width: Math.min(560, root.width * 0.44)
        height: 60

        Row {
            id: buttons
            anchors.horizontalCenter: parent.horizontalCenter
            anchors.top: parent.top
            spacing: theme.metrics.spacingSmall

            ModeButton {
                objectName: "shuffleButton"
                iconName: "shuffle"
                checked: playerVM.shuffle
                tip: checked ? "Shuffle is on" : "Shuffle is off"
                onClicked: playerVM.toggleShuffle()
            }

            DomeButton {
                iconName: "prev"
                tip: "Previous"
                enabled: playerVM.has_current_track
                onClicked: playerVM.previous()
            }

            DomeButton {
                id: playButton
                objectName: "playButton"
                implicitWidth: 42
                styleName: "playerPlay"
                contentItem: Item {
                    PlayPauseGlyph {
                        objectName: "playGlyph"
                        anchors.centerIn: parent
                        size: Math.round(playButton.width * 0.42)
                        ink: playButton.background.ink
                        playing: playerVM.is_playing
                    }
                }
                tip: playerVM.is_playing ? "Pause" : "Play"
                onClicked: playerVM.toggle_playback()
            }

            DomeButton {
                iconName: "next"
                tip: "Next"
                enabled: playerVM.has_current_track || queueVM.rowCount() > 0
                onClicked: playerVM.next()
            }

            ModeButton {
                objectName: "repeatButton"
                readonly property bool one: playerVM.repeatMode === "one"
                iconName: one ? "repeat-one" : "repeat"
                checked: playerVM.repeatMode !== "off"
                tip: one ? "Repeating this song" : checked ? "Repeat is on" : "Repeat is off"
                onClicked: playerVM.cycleRepeatMode()
            }
        }

        Row {
            anchors.left: parent.left
            anchors.right: parent.right
            anchors.bottom: parent.bottom
            spacing: theme.metrics.spacingSmall

            C.Label {
                anchors.verticalCenter: parent.verticalCenter
                width: 38
                horizontalAlignment: Text.AlignRight
                text: Fmt.duration(root.shownPosition)
                color: theme.palette.textTertiary
                textStyle: "fine"
                font.features: ({ "tnum": 1 })
            }

            SeekBar {
                width: parent.width - 38 * 2 - theme.metrics.spacingSmall * 2
                anchors.verticalCenter: parent.verticalCenter
                position: root.shownPosition
                duration: playerVM.duration
                interactive: playerVM.has_current_track
                onScrubbing: function (seconds) { root.scrubPreview = seconds }
                onSeeked: function (seconds) {
                    root.scrubPreview = -1
                    playerVM.seek(seconds)
                }
            }

            C.Label {
                anchors.verticalCenter: parent.verticalCenter
                width: 38
                text: Fmt.duration(playerVM.duration)
                color: theme.palette.textTertiary
                textStyle: "fine"
                font.features: ({ "tnum": 1 })
            }
        }
    }

    // ----------------------------------------------------------------- right

    Row {
        anchors.right: parent.right
        anchors.rightMargin: theme.metrics.spacingLarge
        anchors.verticalCenter: parent.verticalCenter
        spacing: theme.metrics.spacingTiny

        // Backing track. Lit when the instrumental is playing; pressing it with
        // nothing to switch to is not a dead end when a plugin can make one —
        // it offers to. With none, there is nothing to press for.
        TransportButton {
            id: backingButton
            objectName: "backingButton"
            readonly property bool canMake: backingVM.available
            iconName: "mic"
            implicitWidth: 32
            checked: playerVM.backingTrackEnabled && playerVM.currentTrackHasBacking
            enabled: playerVM.has_current_track
                           && (playerVM.currentTrackHasBacking || canMake)
            tip: !playerVM.has_current_track ? "Backing track"
                   : playerVM.currentTrackHasBacking
                     ? (playerVM.backingTrackEnabled ? "Switch to the mix"
                                                     : "Switch to the backing track")
                     : canMake ? "Generate a backing track"
                     : "No backing track for this song"
            onClicked: {
                if (playerVM.currentTrackHasBacking)
                    root.backingToggled()
                else if (canMake)
                    root.backingGenerateRequested()
            }

            // A disabled IconButton stops listening to the pointer, so its own
            // tooltip goes quiet exactly when "why can't I?" is the question.
            HoverHandler {
                id: backingDisabledHover
                enabled: !backingButton.enabled && playerVM.has_current_track
            }
            S.ToolTip {
                text: backingButton.tip
                visible: backingDisabledHover.enabled && backingDisabledHover.hovered
            }
        }

        VolumeControl {
            anchors.verticalCenter: parent.verticalCenter
            volume: playerVM.volume
            onVolumeRequested: function (v) { playerVM.set_volume(v) }
        }
    }
}
