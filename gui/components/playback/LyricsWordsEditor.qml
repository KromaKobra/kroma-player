import QtQuick
import QtQuick.Templates as T
import Quilt.Controls as C
import Quilt.Style as S
import App
import "LyricsLayout.js" as Layout

/*
 * The words of a song as one page of text, to type and paste into like any other.
 *
 * Not Quilt's TextArea, which is a field of a form: it stops growing after 8 lines, and
 * Escape puts the old text back. Nothing here knows about timings. What an edited page
 * does to them is `lyricVM.saveWordsFor`'s to say.
 *
 * With the keyboard on this and not on the page, nothing can be typed, and the keys that
 * undo, save and close still work. That is how a panel comes back from another page.
 */
Item {
    id: root
    readonly property S.ThemeInstance theme: S.ThemeScope.instance

    readonly property alias text: page.text
    readonly property bool changed: page.text !== _opened
    property string _opened: ""
    readonly property bool holdsKeys: activeFocus || page.activeFocus

    signal saveRequested()
    signal cancelRequested()

    function open(words) {
        page.text = words
        _opened = page.text
        page.cursorPosition = 0
        flick.contentY = 0
        page.forceActiveFocus()
    }

    // The window undoes the arrangement of its panels with the same keys, and would get
    // them whenever there is nothing to undo here.
    Keys.onShortcutOverride: event => {
        event.accepted = event.matches(StandardKey.Undo) || event.matches(StandardKey.Redo)
    }
    Keys.onPressed: event => {
        event.accepted = true
        if (event.matches(StandardKey.Save)) saveRequested()
        else if (event.key === Qt.Key_Escape) cancelRequested()
        else if (event.matches(StandardKey.Undo)) page.undo()
        else if (event.matches(StandardKey.Redo)) page.redo()
        else event.accepted = false
    }

    // As wide as the same words are to read.
    readonly property var _shape: Layout.measure(width, height, false)
    readonly property real _padding: Math.round(Math.max(12, _shape.padding))
    readonly property int _size: _shape.size

    // Where each line begins, once one of them wraps. Without that, a wrapped line looks
    // the same as two.
    property list<real> _starts
    function _mark() {
        const lines = page.text.split("\n"), found = []
        if (page.lineCount > lines.length) {
            let at = 0
            for (const line of lines) {
                if (line.trim()) found.push(page.positionToRectangle(at).y)
                at += line.length + 1
            }
        }
        _starts = found
    }

    Flickable {
        id: flick
        anchors.fill: parent
        maximumFlickVelocity: 6000
        flickDeceleration: 3000
        boundsBehavior: Flickable.StopAtBounds
        clip: true
        // The space above and below is not padding of the page, which would cut its text off
        // that far from the edges. Qt gives a short page the whole height besides, so with a
        // margin even that would scroll.
        anchors.topMargin: root.theme.metrics.spacing
        bottomMargin: page.implicitHeight > height ? root.theme.metrics.spacingLarge : 0
        ScrollGesture { target: flick }
        T.ScrollBar.vertical: PaneScrollBar {}

        T.TextArea.flickable: T.TextArea {
            id: page
            objectName: "lyricsPage"
            implicitHeight: contentHeight
            leftPadding: root._padding
            rightPadding: root._padding
            topPadding: 0
            bottomPadding: 0

            wrapMode: TextEdit.Wrap
            textFormat: TextEdit.PlainText
            selectByMouse: true
            font.family: root.theme.type.fontFamily
            font.pixelSize: root._size
            font.weight: Font.Medium
            renderType: root.theme.type.textRenderType
            color: root.theme.palette.text
            selectionColor: root.theme.palette.textSelection
            selectedTextColor: root.theme.palette.text
            Accessible.name: "Words"

            onTextChanged: Qt.callLater(root._mark)
            onLineCountChanged: Qt.callLater(root._mark)
            onContentSizeChanged: Qt.callLater(root._mark)
            onWidthChanged: Qt.callLater(root._mark)

            // What the text did not take. The rest of the window plays, seeks and changes
            // the volume with some of these.
            Keys.priority: Keys.AfterItem
            Keys.onPressed: event => {
                event.accepted = true
                if (event.key === Qt.Key_PageUp) root._page(-1, event.modifiers & Qt.ShiftModifier)
                else if (event.key === Qt.Key_PageDown) root._page(1, event.modifiers & Qt.ShiftModifier)
                else event.accepted = [Qt.Key_Up, Qt.Key_Down, Qt.Key_Left, Qt.Key_Right].includes(event.key)
            }

            Repeater {
                model: root._starts.length
                Rectangle {
                    required property int index
                    objectName: "lyricsLineMark"
                    x: page.leftPadding - 9
                    y: Math.round((root._starts[index] ?? 0) + (page.cursorRectangle.height - height) / 2)
                    width: 2
                    height: Math.round(root._size * 0.8)
                    radius: 1
                    color: root.theme.alpha(root.theme.palette.text, 0.28)
                }
            }

            C.Label {
                x: page.leftPadding
                width: page.width - 2 * x
                visible: page.length === 0 && page.preeditText === ""
                wrapMode: Text.Wrap
                text: "Type or paste the words here"
                textStyle: "tertiary"
                font.pixelSize: root._size
                font.weight: page.font.weight
            }
        }
    }

    function _page(by, selecting) {
        const caret = page.cursorRectangle
        const to = page.positionAt(caret.x, caret.y + caret.height / 2 + by * (flick.height - caret.height))
        if (selecting) page.moveCursorSelection(to)
        else page.cursorPosition = to
    }
}
