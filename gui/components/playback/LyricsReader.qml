import QtQuick
import QtQuick.Controls
import Quilt.Controls as C
import Quilt.Style as S
import App
import "LyricsLayout.js" as Layout

/*
 * Lyrics to read, as large as the panel has room for.
 *
 * Synced ones are centered and follow the song, with the line being sung in the
 * middle. They do until someone scrolls. Then they stay where they were left, and a
 * Sync button is there to go back. Lyrics without timings just scroll.
 *
 * A Column and not a ListView, which guesses how tall the lines are that it has not
 * made yet. Then the middle would be a guess too.
 */
Item {
    id: root
    readonly property S.ThemeInstance theme: S.ThemeScope.instance

    property bool synced: false
    property list<string> lines     // Synced lyrics...
    property list<real> times       // ...and when each line starts, in seconds
    property int current: -1        // The line being sung, or -1 before the first
    property string text            // Lyrics without timings
    property int song: -1           // Whose they are
    property bool seekable: true    // Whether a click on a synced line goes there
    property int next: -1           // A line to point out, which the next tap starts

    signal seekRequested(real seconds)

    // Whether the lyrics go where the song goes. Scrolling ends it. Sync, a click on a
    // line and another song start it again.
    property bool following: true
    function sync() {
        following = true
        _glide()
    }

    readonly property var _shape: Layout.measure(width, height, synced)
    // By itself, so that the text is laid out again only when it changes.
    readonly property int _size: _shape.size
    // Half a panel of nothing at both ends lets the first and the last line get to the middle.
    readonly property real _above: synced ? flick.height / 2 : theme.metrics.spacing
    readonly property real _below: synced ? flick.height / 2 : theme.metrics.spacingLarge * 2

    onCurrentChanged: if (synced && following) _glide()
    onVisibleChanged: _settle()
    onSyncedChanged: {
        _anchor = null
        if (!synced) _put(0)
    }
    onSongChanged: {
        following = true
        _anchor = null
        glide.stop()
        _put(synced ? _middleOf(Math.max(0, current)) : 0)
    }

    // ------------------------------------------------- where it is scrolled to
    //
    // Wheels, touchpads, the scroll bar and the keyboard all end up in contentY, and
    // Qt's movementStarted does not fire for all of them. So whatever is not written
    // here is a person scrolling, unless the lyrics were laid out differently just now:
    // then it is Qt keeping contentY inside of them.

    property bool _writing: false
    property real _extent: 0        // How tall it all was when it was last laid out...
    property real _view: 0          // ...and the panel
    property var _anchor: null      // The line someone left in the middle, and how far down it

    // In whole pixels, as Flickable has it. It would round this later, by itself.
    function _put(y) {
        _writing = true
        flick.contentY = Math.round(Math.max(0, Math.min(y, flick.contentHeight - flick.height)))
        _writing = false
    }

    // Where a line is in the middle of the panel, or a part of the way down it is.
    function _middleOf(index, part = 0.5) {
        const line = rows.itemAt(index)
        return line ? column.y + line.y + line.height * part - flick.height / 2 : 0
    }

    function _glide(index = Math.max(0, current)) {
        glide.stop()
        if (!visible) return _settle()
        // Without motion it can end where it began, and then nothing would be written.
        if (glide.duration <= 0) return _put(_middleOf(index))
        glide.from = flick.contentY
        glide.to = _middleOf(index)
        glide.start()
    }
    property real _glided
    on_GlidedChanged: _put(_glided)
    NumberAnimation {
        id: glide
        target: root
        property: "_glided"
        duration: theme.motion.durationSlow
        easing.type: Easing.OutCubic
    }

    // The panel has another size, or other lyrics. That is not scrolling, so what was
    // in the middle still is, and at once.
    function _settle() {
        _extent = flick.contentHeight
        _view = flick.height
        if (synced && following) {
            glide.stop()
            _put(_middleOf(Math.max(0, current)))
        } else if (_anchor) {
            _put(_middleOf(_anchor.line, _anchor.part))
        }
    }

    function _moved() {
        if (!_writing && flick.contentHeight === _extent && flick.height === _view) _leave()
    }
    function _leave() {
        glide.stop()
        if (synced) following = false
        // Plain lyrics that are at the top stay there.
        _anchor = synced || flick.contentY > 0 ? _inTheMiddle() : null
    }

    function _inTheMiddle() {
        const at = flick.contentY + flick.height / 2 - column.y
        let low = 0, high = rows.count - 1
        while (low < high) {
            const half = Math.ceil((low + high) / 2)
            if (rows.itemAt(half).y - column.spacing / 2 <= at) low = half
            else high = half - 1
        }
        const line = rows.itemAt(low)
        return line ? { line: low, part: Math.max(0, Math.min(1, (at - line.y) / line.height)) } : null
    }

    // --------------------------------------------------------------- the lyrics

    Flickable {
        id: flick
        objectName: "lyricsScroller"
        anchors.fill: parent
        maximumFlickVelocity: 6000
        flickDeceleration: 3000
        boundsBehavior: Flickable.StopAtBounds
        clip: true
        contentWidth: width
        contentHeight: column.y + column.height + root._below
        onContentYChanged: root._moved()
        // On its way to a line, a wheel would be overruled before it moved anything.
        onMovementStarted: if (glide.running) root._leave()
        onContentHeightChanged: root._settle()
        onHeightChanged: root._settle()

        ScrollGesture { target: flick }
        FocusReveal { flickable: flick }
        ScrollBar.vertical: PaneScrollBar { objectName: "lyricsBar" }

        Column {
            id: column
            x: Math.round(root._shape.padding)
            y: root._above
            width: root._shape.column
            spacing: root.synced ? root._shape.gap : 0
            onPositioningComplete: root._settle()

            Repeater {
                id: rows
                model: root.synced ? root.lines : root.text.split("\n")

                delegate: AbstractButton {
                    id: line
                    required property int index
                    required property string modelData
                    // Or one that starts together with it, such as its translation.
                    readonly property bool isCurrent: root.synced && (index === root.current
                        || root.current >= 0 && index < root.times.length && root.times[index] === root.times[root.current])
                    readonly property bool isPast: root.synced && index < root.current && !isCurrent
                    readonly property bool isNext: index === root.next

                    objectName: "lyricsLine"
                    width: column.width
                    implicitHeight: words.implicitHeight
                    enabled: root.synced && root.seekable
                    focusPolicy: Qt.TabFocus    // A click leaves the space bar to the player
                    hoverEnabled: true
                    text: modelData
                    onClicked: {
                        root.following = true
                        root._glide(index)
                        root.seekRequested(root.times[index])
                    }
                    HoverHandler { cursorShape: Qt.PointingHandCursor }

                    background: S.Part {
                        name: "lyricLine"
                        kind: S.Part.Item
                        theme: root.theme
                        hovered: line.hovered
                        focused: line.visualFocus
                        pressed: line.down
                    }
                    // Every line has the same size and weight whether it is sung or not,
                    // or they would wrap differently and move as the song goes on. And its
                    // size is not animated: a Behavior on it never lets it arrive.
                    contentItem: C.Label {
                        id: words
                        text: line.modelData
                        textFormat: Text.PlainText
                        wrapMode: Text.Wrap
                        // Not left, which would be wrong for Hebrew and Arabic.
                        horizontalAlignment: root.synced ? Text.AlignHCenter : undefined
                        font.pixelSize: root._size
                        font.weight: root.synced ? Font.DemiBold : Font.Medium
                        lineHeight: root.synced ? 1.04 : 1.25
                        // What has been sung is out of the way, until someone scrolls to read it.
                        color: line.hovered || line.visualFocus || line.isNext ? Ink.accent(theme)
                             : theme.alpha(theme.palette.text, !root.synced ? 0.82 : line.isCurrent ? 1
                                                             : line.isPast && root.following ? 0.24 : 0.5)
                        Behavior on color { ColorAnimation { duration: theme.motion.duration } }
                    }
                }
            }
        }
    }

    C.Button {
        objectName: "lyricsSync"
        anchors.horizontalCenter: parent.horizontalCenter
        anchors.bottom: parent.bottom
        anchors.bottomMargin: Math.min(theme.metrics.spacingLarge, root.height * 0.06)
        text: "Sync"
        styleName: "lyricSync"
        horizontalPadding: 20
        font.weight: Font.DemiBold
        focusPolicy: Qt.TabFocus
        enabled: root.synced && !root.following
        opacity: enabled ? 1 : 0
        visible: opacity > 0
        Behavior on opacity { NumberAnimation { duration: theme.motion.duration } }
        onClicked: root.sync()
    }
}
