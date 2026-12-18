import QtQuick
import QtQuick.Controls
import Nocturne
import "../../components/artwork"
import "../../components/playback"

// The centrepiece. Large artwork on the left; on the right either synced
// lyrics, when the track carries them, or what is coming up next.
Item {
    id: root

    property bool active: false

    // Whether the page can be seen, which being the current page does not settle:
    // the panel it is in can be behind another tab.
    property bool shown: active
    // The dock panel showing the words, or null while they are on this page.
    property Item lyricsHost: null
    readonly property alias lyrics: lyricsPane

    // Lyrics are read on demand, so tell the backend when they are on screen.
    Binding {
        target: typeof lyricVM !== "undefined" ? lyricVM : null
        property: "active"
        value: root.lyricsHost ? root.lyricsHost.visible : root.shown
    }

    LyricsPane {
        id: lyricsPane
        objectName: "lyricsEditor"
        parent: root.lyricsHost || lyricsSlot
        docked: root.lyricsHost !== null
        messageHost: docked ? lyricsPane : root
    }
    SizeWhileVisible {
        target: lyricsPane
        width: lyricsPane.parent.width
        height: lyricsPane.parent.height
    }

    readonly property bool wide: width > 900

    // Which half has the page: "" | "art" | "words". Read through `wide`, so a
    // stored focus is simply not in effect on a window too narrow to have two
    // halves, and comes back when the window is widened again rather than
    // being thrown away. Anything else reads as no focus: session.json is a
    // file on disk, and the two halves' geometry is decided between them — a
    // third value would leave both of them thinking they had the width.
    //
    // Not named `focus`: that is `Item.focus`.
    readonly property string focusHalf: {
        if (!root.wide)
            return ""
        var stored = Theme.prefs.nowPlayingFocus
        return stored === "art" || stored === "words" ? stored : ""
    }
    readonly property bool split: root.wide && root.focusHalf === ""

    // Writes the pref directly, the way AlbumView's artwork toggle writes
    // `Theme.prefs.albumArtwork` — there is no view-local copy to keep in step
    // with it.
    function toggleFocus(half) {
        Theme.prefs.nowPlayingFocus = Theme.prefs.nowPlayingFocus === half ? "" : half
    }

    // ------------------------------------------------------------ empty state

    Column {
        anchors.centerIn: parent
        spacing: Theme.gap
        visible: !playerVM.has_current_track
        width: parent.width * 0.6

        Icon {
            anchors.horizontalCenter: parent.horizontalCenter
            name: "disc"
            size: 54
            color: Theme.alpha(Theme.text, 0.16)
        }
        Text {
            width: parent.width
            horizontalAlignment: Text.AlignHCenter
            text: "Nothing playing"
            color: Theme.dim
            font.family: Theme.displayFamily
            font.pixelSize: Theme.fzLarge
            font.weight: Font.DemiBold
        }
        Text {
            width: parent.width
            horizontalAlignment: Text.AlignHCenter
            wrapMode: Text.WordWrap
            text: "Pick something from your library, or search for something new."
            color: Theme.faint
            font.family: Theme.fontFamily
            font.pixelSize: Theme.fzBody
        }
    }

    // ---------------------------------------------------------------- content

    Item {
        anchors.fill: parent
        anchors.margins: Theme.gapXl
        visible: playerVM.has_current_track

        // ------------------------------------------------------- artwork side
        Item {
            id: artSide
            objectName: "artSide"
            anchors.left: parent.left
            anchors.top: parent.top
            anchors.bottom: parent.bottom
            visible: root.focusHalf !== "words"
            // Half of what the details pane leaves, less the gutter between the
            // columns. `content` in main.qml is anchored to the panel's left
            // edge, so `parent.width` here already *is* the room available and
            // splitting it needs to know nothing about the panel.
            //
            // Focused, it takes the whole width and its centred Column centres
            // the sleeve in it — the same thing the narrow layout has always
            // done.
            width: root.split ? (parent.width - Theme.gapXl) / 2 : parent.width

            ArtworkPane {
                id: artPane
                anchors.fill: parent
                onDetailsRequested: root.detailsRequested()
            }

            // Hover is tracked by a handler on the half itself rather than by a
            // MouseArea: the pointer spends most of its time over the buttons
            // and the sleeve inside it, and a sibling MouseArea would report a
            // leave at every one of them. The same reasoning TrackTable's
            // `rowHover` states in place.
            HoverHandler { id: artHover }

            // Last child of the half, so it paints over everything in it.
            // Anchored to the column rather than to the half's bottom edge,
            // which is what guarantees it never lands on the button row
            // whatever the title does.
            FocusHandle {
                objectName: "artFocusHandle"
                offered: root.wide
                revealed: artHover.hovered
                focused: root.focusHalf === "art"
                anchors.horizontalCenter: parent.horizontalCenter
                y: artPane.contentBottom + Theme.gapSm
                onToggled: root.toggleFocus("art")
            }
        }

        // --------------------------------------------------------- right side
        Item {
            id: rightSide
            objectName: "rightSide"
            visible: root.wide && root.focusHalf !== "art"
            // Focused, it starts at the content edge instead of at the art
            // half's right edge. The ternary is only there for that: an
            // invisible QML item keeps its geometry and its anchor lines, so
            // `artSide.right` would stay perfectly valid — it would just be in
            // the middle of the page. MenuRow.qml switches an anchor the same
            // way.
            anchors.left: root.focusHalf === "words" ? parent.left : artSide.right
            anchors.leftMargin: root.focusHalf === "words" ? 0 : Theme.gapXl
            anchors.top: parent.top
            anchors.bottom: parent.bottom
            // The other half, by construction rather than by arithmetic — so it
            // cannot drift from artSide if the gutter ever changes. Still
            // whatever is left over; focused, it is left over from a different
            // edge.
            anchors.right: parent.right

            // ------------------------------------------------------ up next
            Item {
                // Measured like the lyrics, for a different budget. A queue row
                // at half width wants it all, which is why this was unmeasured;
                // at full width it no longer does — a row spanning a maximized
                // window puts its duration a foot from its title. Wider than
                // the lyrics' 680 because it is a row budget rather than a
                // line-length one, and half a window is under 820 at every size
                // the window can be, so the split layout is unchanged.
                anchors.top: parent.top
                anchors.bottom: parent.bottom
                anchors.horizontalCenter: parent.horizontalCenter
                width: Math.min(parent.width, 820)
                visible: lyricsPane.docked || !lyricsPane.occupied

                Text {
                    id: upNextTitle
                    anchors.top: parent.top
                    anchors.left: parent.left
                    text: "UP NEXT"
                    color: Theme.faint
                    font.family: Theme.fontFamily
                    font.pixelSize: Theme.fzTiny
                    font.weight: Font.DemiBold
                    font.letterSpacing: 1.4
                }

                // This pane is what a track with no lyrics shows, so it is where
                // the button that goes looking for some belongs. On success the
                // backend announces it, `hasLyrics` flips, and the pair of
                // `visible` bindings above swaps this pane for the words — no
                // switching logic of its own.
                Row {
                    visible: !lyricsPane.docked
                    anchors.right: parent.right
                    anchors.verticalCenter: upNextTitle.verticalCenter
                    spacing: 2

                    IconButton {
                        icon: "stage-mic"
                        iconSize: 16
                        diameter: 28
                        enabledAction: !lyricVM.is_fetching && playerVM.has_current_track
                        tooltip: lyricVM.is_fetching ? "Searching…"
                                                     : "Search for synced lyrics"
                        onClicked: lyricVM.fetchLyrics()
                    }

                    // A search that finds nothing used to be the end of it.
                    // The editor works from an empty document just as well as
                    // from a bad one, so this is the way to type in lyrics the
                    // internet does not have.
                    IconButton {
                        icon: "edit"
                        iconSize: 15
                        diameter: 28
                        enabledAction: playerVM.has_current_track
                        tooltip: "Write lyrics by hand"
                        onClicked: lyricsPane.beginEdit()
                    }
                }

                Text {
                    anchors.centerIn: parent
                    visible: upNext.count === 0
                    text: "Nothing else queued"
                    color: Theme.faint
                    font.family: Theme.fontFamily
                    font.pixelSize: Theme.fzBody
                }

                ListView {
                    id: upNext
                    maximumFlickVelocity: 6000
                    flickDeceleration: 3000
                    ScrollGesture { target: upNext }
                    anchors.top: upNextTitle.bottom
                    anchors.topMargin: Theme.gap
                    anchors.left: parent.left
                    anchors.right: parent.right
                    anchors.bottom: parent.bottom
                    clip: true
                    spacing: 2
                    model: queueVM

                    ScrollBar.vertical: EdgeScrollBar {}

                    delegate: Item {
                        id: nextRow
                        required property int index
                        required property var title
                        required property var artist
                        required property var coverHash
                        required property var duration

                        // Row 0 is the track already playing.
                        readonly property bool upcoming: index > 0
                        width: ListView.view.width
                        height: upcoming ? 52 : 0
                        visible: upcoming

                        Rectangle {
                            anchors.fill: parent
                            anchors.rightMargin: 4
                            radius: Theme.radiusSm
                            color: nextMouse.containsMouse
                                   ? Theme.alpha(Theme.text, 0.06) : "transparent"
                            Behavior on color { ColorAnimation { duration: Theme.fast } }
                        }

                        Row {
                            anchors.fill: parent
                            anchors.leftMargin: 8
                            anchors.rightMargin: 12
                            spacing: Theme.gapSm

                            Text {
                                anchors.verticalCenter: parent.verticalCenter
                                width: 18
                                text: nextRow.index
                                color: Theme.faint
                                font.family: Theme.fontFamily
                                font.pixelSize: Theme.fzTiny
                                font.features: ({ "tnum": 1 })
                                horizontalAlignment: Text.AlignRight
                            }

                            CoverArt {
                                anchors.verticalCenter: parent.verticalCenter
                                width: 36
                                height: 36
                                radius: 6
                                hash: String(nextRow.coverHash || "")
                                placeholderText: String(nextRow.title || "")
                                showPlaceholderGlyph: false
                            }

                            Column {
                                anchors.verticalCenter: parent.verticalCenter
                                width: parent.width - 18 - 36 - 44 - Theme.gapSm * 3
                                spacing: 2

                                Text {
                                    width: parent.width
                                    text: String(nextRow.title || "")
                                    elide: Text.ElideRight
                                    color: Theme.text
                                    font.family: Theme.fontFamily
                                    font.pixelSize: Theme.fzBody
                                    font.weight: Font.Medium
                                }
                                Text {
                                    width: parent.width
                                    text: String(nextRow.artist || "")
                                    elide: Text.ElideRight
                                    color: Theme.faint
                                    font.family: Theme.fontFamily
                                    font.pixelSize: Theme.fzTiny
                                }
                            }

                            Text {
                                anchors.verticalCenter: parent.verticalCenter
                                width: 40
                                horizontalAlignment: Text.AlignRight
                                text: Number(nextRow.duration) > 0
                                      ? Fmt.duration(nextRow.duration) : ""
                                color: Theme.faint
                                font.family: Theme.fontFamily
                                font.pixelSize: Theme.fzTiny
                                font.features: ({ "tnum": 1 })
                            }
                        }

                        MouseArea {
                            id: nextMouse
                            anchors.fill: parent
                            hoverEnabled: true
                            cursorShape: Qt.PointingHandCursor
                            onDoubleClicked: playerVM.play_queue_rows([nextRow.index])
                        }
                    }
                }
            }

            // Where the words go while they are on this page. See lyricsPane.
            Item { id: lyricsSlot; anchors.fill: parent }

            // The mirror of the art half's. A hidden half cannot be hovered, so
            // neither handle needs a `visible` of its own beyond `offered`.
            HoverHandler { id: wordsHover }

            FocusHandle {
                objectName: "wordsFocusHandle"
                offered: root.wide
                revealed: wordsHover.hovered
                focused: root.focusHalf === "words"
                anchors.horizontalCenter: parent.horizontalCenter
                anchors.bottom: parent.bottom
                anchors.bottomMargin: Theme.gapSm
                onToggled: root.toggleFocus("words")
            }
        }
    }

    signal detailsRequested()
}
