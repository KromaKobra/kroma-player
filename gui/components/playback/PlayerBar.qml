import QtQuick
import Quilt.Style as S
import Quilt.Controls as C
import App
import "../artwork"
import "PlayerLayout.js" as PlayerLayout

// The player panel: what is playing, the seek bar and the buttons under it, and
// the volume. PlayerLayout.js says where each of them goes in the layout chosen
// in settings, so a layout is a set of positions and nothing here is drawn twice.
S.Part {
    id: root
    objectName: "playerPanel"
    name: "playerBar"
    kind: S.Part.Panel
    S.ThemeScope.spec: Appearance.player
    theme: S.ThemeScope.instance

    signal artworkClicked()

    // The backing-track toggle reports upward like everything else here — this
    // bar never reaches into the window itself.
    signal backingToggled()
    signal backingGenerateRequested()

    property string layout: Appearance.playerLayout
    readonly property bool compact: layout === "compact"
    readonly property var spot: PlayerLayout.place(layout, width, _rise, spilled)

    // In the colours of the cover, which then fills the left end of the panel too.
    readonly property bool coloured: Appearance.playerIsColoured
    readonly property bool spilled: coloured && PlayerLayout.spills(layout, width)

    implicitHeight: spot.height

    // The arc moves to its new height. To and from Compact the panel changes at
    // once, so the pages above it are laid out one time and not on every frame.
    property real _rise: 0
    property string _before
    onLayoutChanged: _followLayout()
    Component.onCompleted: _followLayout()
    function _followLayout() {
        const moves = _before !== "" && _before !== "compact" && layout !== "compact"
        _before = layout
        arcMotion.stop()
        if (moves) {
            arcMotion.to = PlayerLayout.RISE[layout]
            arcMotion.start()
        } else {
            _rise = PlayerLayout.RISE[layout]
        }
    }
    NumberAnimation {
        id: arcMotion
        target: root
        property: "_rise"
        duration: theme.motion.durationLayout
        easing.type: theme.motion.easing
    }

    // A drag on the seek bar belongs to the song it began in. A song that starts over
    // is another one here, and one whose details are saved is not.
    Connections {
        target: playerVM
        ignoreUnknownSignals: true
        function onTrack_started() { seekBar.cancel() }
    }

    // A song is measured only for someone who looks at the bars.
    Binding {
        target: loudnessVM
        property: "wanted"
        value: Appearance.playerSeekBar === "bars"
    }

    // Chrome, not background: a press that misses a control here must not drop
    // the track selection. First child, so it is behind every control in the
    // bar and only ever sees what they did not want. See the ambient catcher in
    // main.qml.
    MouseArea {
        anchors.fill: parent
        // The mouse's Back and Forward are the window's.
        acceptedButtons: Qt.LeftButton | Qt.RightButton | Qt.MiddleButton
    }

    PlayerBackdrop {
        objectName: "playerBackdrop"
        anchors.fill: parent
        colors: root.coloured ? Appearance.artworkPanel : ({})
        hash: root.spilled ? playerVM.current_track_cover_hash : ""
    }

    Rectangle {
        anchors.top: parent.top
        anchors.left: parent.left
        anchors.right: parent.right
        height: 1
        color: theme.palette.border
    }

    // ------------------------------------------------------------ now playing

    CoverArt {
        objectName: "playerCover"
        visible: !root.spilled
        x: root.spot.cover[0]
        y: root.spot.cover[1]
        width: root.spot.cover[2]
        height: root.spot.cover[3]
        radius: theme.metrics.controlRadius
        tier: 128
        hash: playerVM.current_track_cover_hash
        placeholderText: playerVM.has_current_track ? playerVM.current_track_title : ""
    }

    MouseArea {
        id: coverButton
        objectName: "coverButton"
        // The cover, or as much of the panel's end as it can be made out on.
        readonly property var box: root.spilled ? [0, 0, root.spot.text[0] - 12, root.height] : root.spot.cover
        x: box[0]
        y: box[1]
        width: box[2]
        height: box[3]
        hoverEnabled: true
        cursorShape: Qt.PointingHandCursor
        onClicked: root.artworkClicked()

        S.Part {
            name: "imageScrim"
            kind: S.Part.Item
            theme: S.ThemeScope.instance
            anchors.centerIn: parent
            width: root.spilled ? 34 : parent.width
            height: root.spilled ? 34 : parent.height

            opacity: coverButton.containsMouse ? 1 : 0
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

    Item {
        objectName: "playerText"
        visible: width > 0
        x: root.spot.text[0]
        y: root.spot.text[1]
        width: root.spot.text[2]
        height: root.spot.text[3]

        Column {
            anchors.left: parent.left
            anchors.right: parent.right
            anchors.verticalCenter: parent.verticalCenter
            spacing: 2

            C.Label {
                objectName: "playerTitle"
                width: parent.width
                text: playerVM.has_current_track ? playerVM.current_track_title : "Nothing playing"
                elide: Text.ElideRight
                color: playerVM.has_current_track ? theme.palette.text : theme.palette.textTertiary
                textStyle: "bodyStrong"
            }

            C.Label {
                objectName: "playerArtist"
                width: parent.width
                text: playerVM.has_current_track ? playerVM.current_track_artist : ""
                visible: text !== "" && !(root.compact && activityVM.privateSession)
                elide: Text.ElideRight
                textStyle: "caption"
            }
            C.Label {
                objectName: "privateSessionIndicator"
                width: parent.width
                text: "Private session"
                visible: activityVM.privateSession
                elide: Text.ElideRight
                color: theme.palette.accent
                textStyle: "fine"
                Accessible.name: "Private listening session. History is not being recorded."
            }
        }
    }

    // ---------------------------------------------------------------- the line

    SeekBar {
        id: seekBar
        objectName: "seekBar"
        x: root.spot.seek.x0
        y: root.spot.seek.y - lineY
        width: root.spot.seek.x1 - root.spot.seek.x0
        rise: root.spot.seek.rise
        amp: root.spot.seek.amp
        centred: root.spot.seek.centred
        look: Appearance.playerSeekBar
        playing: playerVM.is_playing
        levels: loudnessVM.levels
        position: playerVM.position
        duration: playerVM.duration
        interactive: playerVM.has_current_track
        onSeeked: function (seconds) { playerVM.seek(seconds) }
    }

    component Time: C.Label {
        required property var box
        x: box[0]
        y: box[1]
        width: box[2]
        height: box[3]
        visible: width > 0
        verticalAlignment: Text.AlignVCenter
        textStyle: "fine"
        font.features: ({ "tnum": 1 })
    }

    // Under the ends of the line, or beside them.
    Time {
        objectName: "elapsedTime"
        box: root.spot.elapsed
        horizontalAlignment: root.spot.seek.beside ? Text.AlignRight : Text.AlignLeft
        text: Fmt.duration(seekBar.shownPosition)
        color: theme.palette.textSecondary
    }
    Time {
        objectName: "songLength"
        box: root.spot.length
        horizontalAlignment: root.spot.seek.beside ? Text.AlignLeft : Text.AlignRight
        text: Fmt.duration(playerVM.duration)
        color: theme.palette.textTertiary
    }

    // ------------------------------------------------------------- the buttons
    // In the order Tab goes through them, whichever way a layout draws them.

    // Tab reaches these buttons and a click does not. A click that took the
    // keyboard out of the page would leave Space pressing the button again
    // instead of pausing, and the other transport keys doing nothing.
    component TransportButton: C.IconButton {
        id: button
        required property var box
        x: box[0]
        y: box[1]
        width: box[2]
        height: box[3]
        visible: width > 0
        styleName: "transportButton"
        focusPolicy: Qt.TabFocus
        contentItem: Item {
            scale: button.background.squish
            S.Icon {
                theme: button.theme
                anchors.centerIn: parent
                size: root.compact ? 16 : 18
                name: button.iconName
                color: button.background.ink
            }
        }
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
            anchors.bottomMargin: root.compact ? 1 : 2
            width: 4
            height: 4
            radius: 2
            color: theme.palette.accent
        }
    }

    ModeButton {
        objectName: "shuffleButton"
        box: root.spot.shuffle
        iconName: "shuffle"
        checked: playerVM.shuffle
        tip: checked ? "Shuffle is on" : "Shuffle is off"
        onClicked: playerVM.toggleShuffle()
    }

    DomeButton {
        objectName: "previousButton"
        box: root.spot.previous
        iconName: "prev"
        tip: "Previous"
        enabled: playerVM.has_current_track
        onClicked: playerVM.previous()
    }

    DomeButton {
        id: playButton
        objectName: "playButton"
        box: root.spot.play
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
        objectName: "nextButton"
        box: root.spot.next
        iconName: "next"
        tip: "Next"
        enabled: playerVM.has_current_track || queueVM.rowCount() > 0
        onClicked: playerVM.next()
    }

    ModeButton {
        objectName: "repeatButton"
        readonly property bool one: playerVM.repeatMode === "one"
        box: root.spot.repeat
        iconName: one ? "repeat-one" : "repeat"
        checked: playerVM.repeatMode !== "off"
        tip: one ? "Repeating this song" : checked ? "Repeat is on" : "Repeat is off"
        onClicked: playerVM.cycleRepeatMode()
    }

    // Filled or not says it, because the accent can be too faint to.
    TransportButton {
        objectName: "favoriteButton"
        box: root.spot.heart
        visible: width > 0 && playerVM.has_current_track
        checked: feedbackVM.currentFavorite
        iconName: checked ? "heart-filled" : "heart"
        tip: checked ? "Remove from favorites" : "Add to favorites"
        onClicked: feedbackVM.toggleCurrentFavorite()
    }

    // Backing track. Lit when the instrumental is playing; pressing it with
    // nothing to switch to is not a dead end when a plugin can make one —
    // it offers to. With none, there is nothing to press for.
    TransportButton {
        id: backingButton
        objectName: "backingButton"
        readonly property bool canMake: backingVM.available
        box: root.spot.backing
        iconName: "mic"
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
        readonly property var mute: root.spot.mute
        readonly property var slider: root.spot.volume
        visible: mute[2] > 0
        x: mute[0]
        y: mute[1]
        height: mute[3]
        buttonSize: mute[2]
        spacing: slider[0] - mute[0] - mute[2]
        sliderWidth: slider[2]
        volume: playerVM.volume
        onVolumeRequested: function (v) { playerVM.set_volume(v) }
    }
}
