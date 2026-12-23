import QtQuick
import Quilt.Style as S
import Quilt.Controls as C

// Consistent page header. Anything declared inside lands in the right-aligned
// action row. Where that has no room beside the words it goes under them, on as
// many lines as it takes, so do not anchor what you put in it.
//
// A page opened inside a tab sets `showBack` and gets the same leading arrow,
// in the same place, that DetailHero gives the artist, album and playlist
// pages — so going up a level is one control wherever you are.
Item {
    id: root
    readonly property S.ThemeInstance theme: S.ThemeScope.instance

    property string title: ""
    property string subtitle: ""
    // Where a page's words begin. The rest of the page can use it too. It changes
    // where the heading of the panel does, see PanelChrome.
    property int sideMargin: width < 420 ? theme.metrics.spacing : theme.metrics.spacingHuge
    property bool showBack: false
    // A live panel has its title in its heading, and Back is in the title bar. On its way
    // from one window to another it is in none.
    readonly property bool bare: !root.Window.window || !!root.Window.window.workspace
    readonly property bool hasBack: showBack && !bare
    // Names where the arrow goes, not just that it goes back.
    property string backTooltip: "Back"

    signal backRequested()

    default property alias actions: actionRow.data

    // What the actions take on one line. Not read off the row, which may have wrapped.
    readonly property real actionsWidth: {
        let sum = 0
        for (const action of actionRow.visibleChildren)
            if (action.width > 0) sum += action.width + actionRow.spacing
        return Math.max(0, sum - actionRow.spacing)
    }
    readonly property real room: width - sideMargin - words.x
    readonly property bool stacked: actionsWidth > 0
        && room < actionsWidth + theme.metrics.spacing + Math.min(110, words.wanted)

    // Where the actions begin when they are under the words, if there are any.
    readonly property real under: theme.metrics.spacingSmall + (words.height > 0 ? words.height + theme.metrics.spacingSmall : 0)

    implicitHeight: stacked ? under + actionRow.height + theme.metrics.spacing : 74

    C.IconButton {
        id: backButton
        objectName: "viewHeaderBack"
        visible: root.hasBack
        anchors.left: parent.left
        anchors.leftMargin: theme.metrics.spacingLarge
        y: Math.floor(((root.stacked ? words.y * 2 + words.height : root.height) - height) / 2)
        iconName: "chevron-left"
        implicitWidth: 34
        implicitHeight: implicitWidth
        tip: root.backTooltip
        Accessible.role: Accessible.Button
        Accessible.name: root.backTooltip
        onClicked: root.backRequested()
    }

    Column {
        id: words
        x: root.hasBack ? backButton.x + backButton.width + theme.metrics.spacingSmall : root.sideMargin
        y: root.stacked ? theme.metrics.spacingSmall : Math.floor((root.height - height) / 2)
        width: root.stacked ? root.room : actionRow.x - theme.metrics.spacing - x
        spacing: 3
        // Text that is asked its width for the first time works it out there and then, which
        // is no time to be in the middle of this. So it is asked from the start.
        readonly property real title: heading.implicitWidth
        readonly property real wanted: Math.max(root.bare ? 0 : title, note.implicitWidth)

        C.Label {
            id: heading
            width: parent.width
            text: root.title
            visible: !root.bare
            elide: Text.ElideRight
            color: theme.palette.text
            textStyle: "pageTitle"
            font.weight: Font.DemiBold
            font.letterSpacing: -0.3
        }

        C.Label {
            id: note
            width: parent.width
            text: root.subtitle
            visible: text !== ""
            elide: Text.ElideRight
            textStyle: "meta"
        }
    }

    Flow {
        id: actionRow
        x: root.stacked ? root.sideMargin : root.width - root.sideMargin - width
        y: root.stacked ? root.under : Math.floor((root.height - height) / 2)
        // A hair more than they need: sums of the same widths can differ in the last digit.
        width: root.stacked ? root.width - 2 * root.sideMargin : root.actionsWidth + .01
        spacing: theme.metrics.spacingSmall
    }
}
