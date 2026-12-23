import QtQuick
import QtQuick.Controls
import Quilt.Controls as C
import Quilt.Style as S
import App
import "../controls"

/*
 * Synced lyrics where a line is as tall as it is long, so that a wrong timing can be seen
 * and dragged right:
 *
 *     y(time) = time * pxPerSec
 *
 * There is no least height, at any zoom. A line that is too short for its words does not
 * show them until someone zooms in.
 *
 * Lines that start together share a block, one under the other, with one edge to drag.
 *
 * This is the drawing and the mouse. What a drag or a typed time does to the lyrics is
 * asked for with signals. The words are only here to tell the lines apart.
 */
Item {
    id: root
    readonly property S.ThemeInstance theme: S.ThemeScope.instance

    property list<real> times       // When each line starts, in seconds, or -1
    property list<string> lines
    property list<int> estimated    // The lines whose time is a guess
    property real extent: 1         // How long it all is, in seconds
    property real position: 0       // Where the song is...
    property bool live: true        // ...if it is the song these lyrics are of
    property bool later: false      // Whether a drag takes every later line along, as Ctrl does

    property int selected: -1       // The line that was clicked

    signal seekRequested(real seconds)
    // Around a drag, and each step of it. A press alone is not one.
    signal dragBegan()
    signal dragged(int index, real seconds, bool later)
    signal dragEnded(bool keep)
    signal typed(int index, string text)

    readonly property real gutter: 66       // For the times
    property real pxPerSec: 25              // Shows a line of four seconds with room to read it
    readonly property real minPxPerSec: 10  // A verse at a time
    readonly property real maxPxPerSec: 400 // A pixel is less than anyone can hear

    // When each line ends, which is when the next one starts that starts later. And how many
    // lines that start with it are above it, and whether there are any below.
    readonly property var _blocks: {
        const ends = new Array(times.length), above = new Array(times.length), last = new Array(times.length)
        let next = extent, start = -1, count = 0
        for (let index = times.length - 1; index >= 0; index--) {
            last[index] = times[index] !== start
            if (times[index] >= 0 && last[index]) {
                if (start >= 0) next = start
                start = times[index]
            }
            ends[index] = next
        }
        start = -1
        for (let index = 0; index < times.length; index++) {
            if (times[index] < 0) continue
            count = times[index] === start ? count + 1 : 0
            start = times[index]
            above[index] = count
        }
        return { ends, above, last }
    }

    // --------------------------------------------------------------- the zoom

    function zoomIn() { zoomAt(1, flick.height / 2) }
    function zoomOut() { zoomAt(-1, flick.height / 2) }
    // The moment that is this far down stays there.
    function zoomAt(way, down) {
        const was = pxPerSec, now = Math.max(minPxPerSec, Math.min(maxPxPerSec, way > 0 ? was * 1.25 : was / 1.25))
        if (now === was) return
        const moment = (flick.contentY + down) / was
        _adjusting += 1
        pxPerSec = now
        flick.contentY = _bounded(moment * now - down)
        _written = flick.contentY
        _adjusting -= 1
    }

    // ---------------------------------------------------- following the song

    // Whether the playhead is kept in sight. Scrolling ends it, a seek starts it again.
    property bool follow: true
    onFollowChanged: _keepUp()
    // Not while something is held or typed, or it would move away from under the hand.
    readonly property bool _busy: _dragging >= 0 || _typing >= 0
    on_BusyChanged: _keepUp()
    property int _dragging: -1
    property bool _taking: false            // whether that drag takes later lines along
    property bool _dropped: false           // whether it ended with the button still down
    readonly property bool dragging: _dragging >= 0
    // Puts back what is held. The rest of the drag does nothing.
    function letGo() {
        _dropped = true
        _drop(false)
    }
    function _drop(keep) {
        dragEnded(keep)
        _dragging = -1
    }

    // The song says where it is a few times a second. In between the playhead glides there.
    // A seek has to stop that, so it is not a Behavior.
    property real playheadY: 0
    onPlayheadYChanged: _keepUp()
    NumberAnimation {
        id: glide
        target: root
        property: "playheadY"
        duration: 260
    }
    function _place(gliding) {
        glide.stop()
        const to = position * pxPerSec
        if (!gliding) return playheadY = to
        glide.from = playheadY
        glide.to = to
        glide.start()
    }
    function snap() {
        _place(false)
        follow = true
        _keepUp()
    }
    // Out of sight a glide would still make the whole window draw.
    onPositionChanged: if (visible) _place(true)
    onPxPerSecChanged: _place(false)
    onVisibleChanged: {
        _place(false)
        _keepUp()
    }
    Component.onCompleted: _place(false)

    // Wheels, touchpads and the scroll bar all end up in contentY. So whatever is not
    // written here is a person scrolling.
    property real _written: 0
    property int _adjusting: 0
    function _bounded(y) { return Math.max(0, Math.min(y, flick.contentHeight - flick.height)) }
    function _setContentY(y) {
        _adjusting += 1
        flick.contentY = _bounded(y)
        _written = flick.contentY
        _adjusting -= 1
    }
    // A third of the way down, to see what a drag just did and what comes next.
    function _keepUp() {
        if (follow && live && visible && !_busy) _setContentY(playheadY - flick.height * 0.35)
    }

    // Puts a line where it can be seen, if it is not.
    function reveal(index) {
        const top = times[index] * pxPerSec
        if (top >= flick.contentY && top + 40 <= flick.contentY + flick.height) return
        follow = false
        _setContentY(top - flick.height * 0.35)
    }

    // -------------------------------------------------------- typing a time

    property int _typing: -1
    function _type(index) {
        _typing = index
        field.text = Fmt.timecode(times[index])
        field.activate()
    }
    // Takes what was typed so far, as a click elsewhere does.
    function finishTyping() { if (_typing >= 0) field.focus = false }
    function _typed() {
        _typing = -1
        field.focus = false     // The keyboard goes back to the editor this is in
    }

    FontMetrics {
        id: metrics
        font.family: root.theme.type.fontFamily
        font.pixelSize: root.theme.type.fontSize
    }

    Flickable {
        id: flick
        objectName: "lyricsTimelineFlick"
        anchors.fill: parent
        maximumFlickVelocity: 6000
        flickDeceleration: 3000
        boundsBehavior: Flickable.StopAtBounds
        clip: true
        contentWidth: width
        contentHeight: root.extent * root.pxPerSec
        ScrollGesture { target: flick }
        ScrollBar.vertical: PaneScrollBar {}
        onContentYChanged: if (root._adjusting === 0 && Math.abs(contentY - root._written) >= 0.5) root.follow = false

        Item {
            id: content
            width: flick.width
            height: flick.contentHeight

            // Fainter than a line, so that they stand on it, and the time before the first
            // one is seen to be there.
            Rectangle {
                anchors.fill: parent
                anchors.leftMargin: root.gutter
                color: root.theme.alpha(root.theme.palette.text, 0.02)
            }

            // Anywhere but on an edge or a time, a click goes to that moment.
            MouseArea {
                anchors.fill: parent
                preventStealing: true
                property real from: 0
                property bool scrubbing: false
                function go(y) { root.seekRequested(Math.max(0, y / root.pxPerSec)) }

                onPressed: mouse => {
                    from = mouse.y
                    scrubbing = false
                    const at = mouse.y / root.pxPerSec
                    root.selected = root.times.findIndex((time, line) => time >= 0 && time <= at && at < root._blocks.ends[line])
                }
                onPositionChanged: mouse => {
                    scrubbing = scrubbing || Math.abs(mouse.y - from) >= 5
                    if (scrubbing) go(mouse.y)
                }
                onReleased: mouse => { if (!scrubbing) go(mouse.y) }
            }

            // Both of these count the lines and look them up. Given the lists, they would
            // make every line again on each step of a drag, and drop what is held.
            Repeater {
                model: root.times.length

                delegate: Item {
                    id: block
                    objectName: "lyricsBlock"
                    required property int index
                    readonly property int line: index
                    readonly property real start: root.times[index] ?? -1
                    readonly property real end: root._blocks.ends[index] ?? start
                    readonly property int above: root._blocks.above[index] ?? 0
                    readonly property bool last: root._blocks.last[index] ?? true
                    readonly property bool current: root.live && root.position >= start && root.position < end
                    readonly property bool guess: root.estimated.includes(index)
                    // How many lines of text there is room for.
                    readonly property int room: Math.floor((height - 4) / metrics.lineSpacing) - above
                    readonly property real down: above * metrics.lineSpacing

                    y: start * root.pxPerSec
                    width: content.width
                    height: Math.max(0, (end - start) * root.pxPerSec)
                    // A blank line without a time is only space between two verses.
                    visible: start >= 0

                    HoverHandler { id: over }
                    S.Part {
                        anchors.fill: parent
                        anchors.leftMargin: root.gutter
                        visible: block.above === 0
                        name: "lyricBlock"
                        kind: S.Part.Item
                        theme: root.theme
                        hovered: over.hovered
                        checked: block.current
                        focused: root.times[root.selected] === block.start
                    }

                    AbstractButton {
                        id: time
                        objectName: "lyricsTime"
                        readonly property int line: block.index
                        y: Math.min(4, (block.height - height) / 2) + block.down
                        width: root.gutter
                        height: metrics.lineSpacing + 2
                        visible: block.room > 0
                        focusPolicy: Qt.TabFocus
                        hoverEnabled: true
                        text: (block.guess ? "~" : "") + Fmt.timecode(block.start)
                        Accessible.description: "Type another time"
                        onClicked: root._type(block.index)
                        HoverHandler { cursorShape: Qt.IBeamCursor }
                        background: S.Part {
                            anchors.fill: parent
                            anchors.margins: 1
                            name: "lyricLine"
                            kind: S.Part.Item
                            theme: root.theme
                            hovered: time.hovered
                            focused: time.visualFocus
                        }
                        contentItem: C.Label {
                            text: time.text
                            textStyle: "small"
                            horizontalAlignment: Text.AlignRight
                            verticalAlignment: Text.AlignVCenter
                            rightPadding: 6
                            font.features: ({ "tnum": 1 })
                            color: block.guess ? root.theme.palette.warning
                                 : block.current || time.hovered ? root.theme.palette.text : root.theme.palette.textSecondary
                        }
                    }

                    Column {
                        x: root.gutter + 10
                        y: Math.min(5, (block.height - metrics.lineSpacing) / 2) + block.down
                        width: block.width - x - 14
                        visible: block.room > 0

                        C.Label {
                            objectName: "lyricsBlockWords"
                            readonly property int line: block.index
                            width: parent.width
                            text: (root.lines[block.index] ?? "").trim() || "♪"
                            textFormat: Text.PlainText
                            wrapMode: Text.Wrap
                            elide: Text.ElideRight
                            maximumLineCount: block.last ? Math.max(1, block.room - (guess.visible ? 1 : 0)) : 1
                        }
                        C.Label {
                            id: guess
                            objectName: "lyricsGuess"
                            readonly property int line: block.index
                            width: parent.width
                            visible: block.guess && block.last && block.room > 1
                            elide: Text.ElideRight
                            text: "Estimated, check it"
                            textStyle: "small"
                            color: root.theme.palette.warning
                        }
                    }
                }
            }

            Rectangle {
                objectName: "lyricsPlayhead"
                visible: root.live
                x: root.gutter
                y: root.playheadY - 1
                width: content.width - x
                height: 2
                color: root.theme.palette.accent
            }

            // The top of a line is when it starts. On top of the rest, so that a few pixels
            // around it always take hold of it.
            Repeater {
                model: root.times.length

                delegate: MouseArea {
                    id: edge
                    objectName: "lyricsBoundary"
                    required property int index
                    readonly property int line: index
                    readonly property real start: root.times[index] ?? -1
                    readonly property bool lit: containsMouse || pressed
                        || root._dragging === index || root._taking && root._dragging >= 0 && index > root._dragging

                    x: root.gutter
                    y: start * root.pxPerSec - height / 2
                    width: content.width - x
                    height: 11
                    visible: start >= 0 && root._blocks.above[index] === 0
                    hoverEnabled: true
                    preventStealing: true
                    cursorShape: Qt.SizeVerCursor

                    // Held where it was taken hold of, not by its middle.
                    property real grip: 0
                    property real from: 0

                    onPressed: mouse => {
                        root._dropped = false
                        from = mapToItem(content, 0, mouse.y).y
                        grip = from - start * root.pxPerSec
                        root._taking = root.later || !!(mouse.modifiers & Qt.ControlModifier)
                    }
                    onPositionChanged: mouse => {
                        if (!pressed || root._dropped) return
                        const y = mapToItem(content, 0, mouse.y).y
                        if (root._dragging < 0) {
                            if (Math.abs(y - from) < 2) return
                            root._dragging = index
                            root.selected = index
                            root.dragBegan()
                        }
                        root.dragged(index, (y - grip) / root.pxPerSec, root._taking)
                    }
                    onReleased: {
                        if (root._dropped) return
                        if (root._dragging >= 0) return root._drop(true)
                        root.selected = index
                        root.seekRequested(start)
                    }
                    onCanceled: if (root._dragging >= 0) root._drop(false)

                    Rectangle {
                        anchors.verticalCenter: parent.verticalCenter
                        width: parent.width
                        height: edge.lit ? 2 : 1
                        color: edge.lit ? root.theme.palette.accent : root.theme.palette.border
                        Behavior on color { ColorAnimation { duration: root.theme.motion.durationFast } }
                    }
                    S.ToolTip {
                        text: root.later ? "Drag to move this line and every later one"
                                         : "Drag to change when this line starts. Hold Ctrl to move every later line too"
                        visible: edge.containsMouse && !edge.pressed
                    }
                }
            }

            C.TextField {
                id: field
                objectName: "lyricsTimeField"
                visible: root._typing >= 0
                x: 2
                y: Math.max(0, Math.min((root.times[root._typing] ?? 0) * root.pxPerSec
                                        + (root._blocks.above[root._typing] ?? 0) * metrics.lineSpacing, content.height - height))
                width: 100      // Less than this would show only the end of a time
                font.features: ({ "tnum": 1 })
                onEdited: value => { if (root._typing >= 0) root.typed(root._typing, value) }
                onAccepted: root._typed()
                onActiveFocusChanged: if (!activeFocus && root._typing >= 0) root._typed()
                Keys.onEscapePressed: event => {
                    event.accepted = true
                    root._typed()
                }
            }
        }
    }

    // Only zooming. A plain wheel is Qt's.
    Item {
        anchors.fill: flick
        WheelHandler {
            target: null
            acceptedModifiers: Qt.ControlModifier
            acceptedDevices: PointerDevice.Mouse | PointerDevice.TouchPad
            onWheel: event => {
                const by = event.angleDelta.y || event.pixelDelta.y
                if (by) root.zoomAt(by, event.y)
            }
        }
    }
}
