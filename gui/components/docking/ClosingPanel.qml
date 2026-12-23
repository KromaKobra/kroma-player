import QtQuick
import Quilt.Style as S

// A panel that has closed, for the moment it takes the ones beside it to close over it.
//
// Only something to look at. The layout, Back and undo are done with the panel by now, and
// its page is drawn in here until this goes. See DockShell.hostOf(). Quilt moves the panels
// that get its space, and this is whatever they have not covered yet: it keeps no time of
// its own, so there is never a gap between them, or anything drawn twice.
Item {
    id: closing
    objectName: "closingPanel"
    readonly property S.ThemeInstance theme: S.ThemeScope.instance

    required property var shell         // the DockShell it was in
    required property string place      // the id it had
    required property string page
    required property bool editor       // whether the editor was in it, and is drawn here as well
    required property rect was          // where it was
    required property bool inRow        // the others come from the left and right, not from above and below
    // Quilt's items for the panels that close over it. At the end of a row or column there
    // is only one.
    required property Item before
    required property Item after
    readonly property alias body: copy.body
    readonly property Item side: editor ? copy.side : null
    readonly property Item heading: copy.chrome.pageSlot

    readonly property real start: before ? (inRow ? before.x + before.width : before.y + before.height)
                                         : (inRow ? was.x : was.y)
    readonly property real end: after ? (inRow ? after.x : after.y)
                                      : (inRow ? was.x + was.width : was.y + was.height)
    readonly property real extent: Math.max(0, end - start)
    x: inRow ? start : was.x
    y: inRow ? was.y : start
    width: inRow ? extent : was.width
    height: inRow ? was.height : extent
    clip: true

    Item {
        // It stays where it was and as large, and is covered.
        x: closing.was.x - closing.x
        y: closing.was.y - closing.y
        width: closing.was.width
        height: closing.was.height
        // Where Qt draws without a graphics card, an icon that is covered altogether is
        // drawn as if nothing did, and stays. In a layer it is only part of a picture.
        layer.enabled: GraphicsInfo.api === GraphicsInfo.Software
        PagePanel {
            id: copy
            anchors.fill: parent
            visible: true       // Quilt does this for the ones it has
            panelId: closing.place
            shell: closing.shell
            edited: closing.editor
            slides: false
        }
    }
    // Quilt draws the line between two panels in the one to the right or below, for the
    // layout there is now. So it has the one on that side, and this has the other.
    S.Part {
        kind: S.Part.PanelDivider
        theme: closing.theme
        x: closing.inRow && !closing.before ? closing.width - width : 0
        y: !closing.inRow && !closing.before ? closing.height - height : 0
        width: closing.inRow ? 1 : closing.width
        height: closing.inRow ? closing.height : 1
    }
    // Nothing in it can be used any more.
    MouseArea {
        anchors.fill: parent
        acceptedButtons: Qt.AllButtons
        hoverEnabled: true
        onWheel: event => event.accepted = true
    }

    // As long as Quilt leaves its own motion on.
    Timer {
        running: true
        interval: closing.shell.style.animationDuration + 50
        onTriggered: closing.finish()
    }
    function finish() {
        if (shell.leaving !== closing) return
        shell.leaving = null
        visible = false
        destroy()
    }
}
