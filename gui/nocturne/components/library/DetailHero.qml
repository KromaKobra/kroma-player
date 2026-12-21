import QtQuick
import Quilt.Controls as C
import Quilt.Style as S
import App
import "../artwork"
import "../chips"
import "../controls"

// The banner at the top of a collection's own page — a playlist, an artist, an
// album. One band, one set of controls, three callers.
//
// It began as the playlist page's hero and stayed there for a while, which left
// the artist and album pages on an older, flatter arrangement: a ViewHeader full
// of text buttons and a small portrait that scrolled away with the list. Three
// pages that are the same kind of page read as three different products. This is
// that hero, lifted out, so there is exactly one of it.
//
// Purely presentational by construction: it takes values and emits intentions,
// and never names a view model. That is what lets the album page bind
// `albumTracksVM` and the artist page bind a TrackQuery into the same component
// without either of them knowing about the other.
Item {
    id: root
    readonly property S.ThemeInstance theme: S.ThemeScope.instance
    readonly property S.Part artworkShape: S.Part { name: "artwork"; kind: S.Part.Item; theme: S.ThemeScope.instance; showFace: false }

    // What it is, in small caps above the name — "PLAYLIST", "ARTIST", "ALBUM".
    property string kicker: ""
    property string title: ""
    property string coverHash: ""

    // A square sleeve for a record, a circle for a person. That is the whole
    // visual difference between the three pages, and it is one number.
    property real artRadius: artworkShape.style?.radius ?? theme.metrics.radius
    // The placeholder's disc glyph belongs to artwork, not to a face; the
    // artist page turns it off and keeps only the initial.
    property bool artGlyph: true

    property int trackCount: 0
    property int totalDuration: 0

    // Who is on it, as chips beside the count: `[{artistId, name, imageHash,
    // trackCount, isMain}]`. Empty for the artist and playlist pages, which
    // have no such question to answer — a playlist is not a thing anybody is
    // *on*, and an artist page would be naming the artist you are already
    // looking at.
    property var contributors: []
    signal contributorClicked(int artistId)

    // The two marks that ride beside the count. Both collapse when off.
    property bool complete: false
    // Where the page's artist or album is identified, in its plugin's words,
    // and that plugin's picture for it. "" — not identified, and no mark.
    property string identifiedLabel: ""
    property string identifiedIcon: ""

    property bool canPlay: false
    property bool canShuffle: false

    property bool showExport: false
    property bool canExport: false

    // An amber pip on the overflow button. Set when something on this page
    // needs the user's attention and the thing that fixes it is in the menu —
    // a menu is a place you have to think to open, so it has to ask.
    property bool menuAlert: false
    property string menuAlertTooltip: ""

    property string backTooltip: "Back"
    property bool showBack: true

    // In a dock panel use a shorter band with text buttons.
    property bool compact: false
    // Where the count goes when the buttons need the row to themselves. A panel
    // beside another can leave it this narrow.
    readonly property bool crowded: compact || width < (showExport ? 730 : 620)

    signal backRequested()
    signal playRequested()
    signal shuffleRequested()
    signal exportRequested()
    signal menuRequested()

    // Shuffle is a GUI-side shuffle — the backend has no shuffle mode, only a
    // queue — so the three pages each had their own copy of this. One copy, on
    // the component whose button asks for it.
    function shuffled(ids) {
        for (var i = ids.length - 1; i > 0; i--) {
            var j = Math.floor(Math.random() * (i + 1))
            var t = ids[i]; ids[i] = ids[j]; ids[j] = t
        }
        return ids
    }

    height: compact ? 150 : 232
    clip: true

    S.Part {
        anchors.fill: parent
        name: "detailCanvas"
        kind: S.Part.Canvas
        readonly property string artwork: root.coverHash ? "image://cover/" + root.coverHash : ""
    }

    // Right-click anywhere on the band gets the same menu the overflow button
    // gives. Taking only the right button leaves every left-click to the
    // controls stacked above this, and their own MouseAreas take only the left
    // button, so a right-click over one falls through to here.
    MouseArea {
        anchors.fill: parent
        acceptedButtons: Qt.RightButton
        onClicked: root.menuRequested()
    }

    C.IconButton {
        objectName: "heroBack"
        // A live panel has its history in its heading.
        visible: root.showBack && !root.Window.window?.workspace
        anchors.left: parent.left
        anchors.leftMargin: root.compact ? theme.metrics.spacingTiny : theme.metrics.spacingLarge
        anchors.top: parent.top
        anchors.topMargin: root.compact ? theme.metrics.spacingTiny : theme.metrics.spacing
        iconName: "chevron-left"
        implicitWidth: 34
        implicitHeight: implicitWidth
        tip: root.backTooltip
        onClicked: root.backRequested()
    }

    Row {
        anchors.left: parent.left
        anchors.leftMargin: root.compact ? theme.metrics.spacing : theme.metrics.spacingHuge
        anchors.right: parent.right
        anchors.rightMargin: root.compact ? theme.metrics.spacing : theme.metrics.spacingHuge
        anchors.bottom: parent.bottom
        anchors.bottomMargin: root.compact ? theme.metrics.spacing : theme.metrics.spacingLarge
        spacing: root.compact ? theme.metrics.spacing : theme.metrics.spacingLarge

        CoverArt {
            id: heroArt
            width: root.compact ? 84 : 152
            height: width
            radius: root.artRadius * width / 152
            tier: 512
            hash: root.coverHash
            placeholderText: root.title
            showPlaceholderGlyph: root.artGlyph
        }

        Column {
            anchors.bottom: parent.bottom
            width: parent.width - heroArt.width - parent.spacing
            spacing: root.compact ? 4 : 8

            C.Label {
                width: parent.width
                elide: Text.ElideRight
                text: root.kicker + (root.crowded && root.trackCount > 0
                    ? " · " + Fmt.count(root.trackCount, "track").toUpperCase() : "")
                color: theme.palette.accent2
                textStyle: "micro"
                font.weight: Font.DemiBold
                font.letterSpacing: 1.6
            }

            C.Label {
                width: parent.width
                text: root.title
                elide: Text.ElideRight
                color: theme.palette.text
                textStyle: root.compact ? "heading" : "hero"
                font.weight: Font.DemiBold
                font.letterSpacing: root.compact ? -0.3 : -1
            }

            // Transport on the left, export and the overflow menu on the right.
            // The wrapper exists only so those can anchor to the far edge
            // without the Row stretching the buttons apart.
            Item {
                width: parent.width
                height: transportRow.height

                Row {
                    id: transportRow
                    spacing: theme.metrics.spacingSmall

                    C.Button {
                        objectName: "heroPlay"
                        text: "Play"
                        iconName: root.compact ? "" : "play"
                        horizontalPadding: root.compact ? 12 : 16
                        primary: true
                        enabled: root.canPlay
                        onClicked: root.playRequested()
                    }
                    C.Button {
                        text: "Shuffle"
                        iconName: root.compact ? "" : "shuffle"
                        horizontalPadding: root.compact ? 12 : 16
                        enabled: root.canShuffle
                        onClicked: root.shuffleRequested()
                    }

                    // The count, and the two things that can be said about it.
                    // Tighter than the row's own spacing so the marks read as
                    // belonging to the number rather than as two more controls.
                    Row {
                        spacing: 6

                        C.Button {
                            visible: !root.crowded
                            text: Fmt.count(root.trackCount, "track")
                                  + (root.trackCount > 0
                                     ? " · " + Fmt.longDuration(root.totalDuration) : "")
                            flat: true
                            enabled: false
                        }

                        CompleteMark {
                            anchors.verticalCenter: parent.verticalCenter
                            complete: root.complete
                        }

                        IdentifiedMark {
                            anchors.verticalCenter: parent.verticalCenter
                            label: root.identifiedLabel
                            iconSource: root.identifiedIcon
                        }
                    }
                }

                // The credits, in whatever room is left between the transport
                // and the buttons on the far edge.
                //
                // Anchored between the two rows rather than added as a fourth
                // child of `transportRow`: that Row sizes itself to its
                // children, so a child whose width came from the leftover space
                // would be contributing to the width it was measuring. Anchoring
                // left-to-right gives the strip exactly the gap without either
                // row knowing it is there, which is also why the band's height
                // never moves.
                ContributorChips {
                    anchors.left: transportRow.right
                    anchors.leftMargin: root.compact ? theme.metrics.spacingTiny : theme.metrics.spacingLarge
                    anchors.right: rightRow.left
                    anchors.rightMargin: root.compact ? theme.metrics.spacingTiny : theme.metrics.spacingLarge
                    anchors.verticalCenter: transportRow.verticalCenter

                    // A narrow window leaves a gap that is nearly nothing, and a
                    // strip showing only "+7" is worse than no strip.
                    visible: width > 40

                    contributors: root.contributors
                    onArtistOpened: function (id) { root.contributorClicked(id) }
                }

                Row {
                    id: rightRow
                    anchors.right: parent.right
                    anchors.verticalCenter: transportRow.verticalCenter
                    spacing: theme.metrics.spacingTiny

                    C.Button {
                        anchors.verticalCenter: parent.verticalCenter
                        text: "Export"
                        iconName: "download"
                        visible: root.showExport && !root.compact
                        enabled: root.canExport
                        onClicked: root.exportRequested()
                    }

                    Item {
                        anchors.verticalCenter: parent.verticalCenter
                        width: 32
                        height: 32

                        C.IconButton {
                            anchors.fill: parent
                            iconName: "more"
                            implicitWidth: 32
                            implicitHeight: implicitWidth
                            tip: "More"
                            onClicked: root.menuRequested()
                        }

                        // Straddles the button's corner rather than sitting
                        // beside it: the point being made is that *this button*
                        // is where the answer is, and a pip floating next to it
                        // would be a second thing to read. The bed is the page
                        // background, which is what the hero's scrim is already
                        // pushing the artwork toward, so the glyph keeps its
                        // contrast over a bright cover.
                        Rectangle {
                            id: alertPip
                            objectName: "menuAlertPip"
                            anchors.right: parent.right
                            anchors.top: parent.top
                            anchors.rightMargin: -2
                            anchors.topMargin: -2
                            width: 16
                            height: 16
                            radius: width / 2
                            color: theme.palette.canvas
                            visible: root.menuAlert

                            S.Icon {
                                theme: S.ThemeScope.instance
                                anchors.centerIn: parent
                                name: "warning"
                                size: 11
                                strokeWidth: 1.0
                                color: theme.palette.warning
                            }

                            HoverHandler { id: alertHover }

                            S.ToolTip {
                                text: root.menuAlertTooltip
                                visible: alertPip.visible && alertHover.hovered
                                        && root.menuAlertTooltip !== ""
                            }
                        }
                    }
                }
            }
        }
    }
}
