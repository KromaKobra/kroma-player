import QtQuick
import Quilt.Style as S
import Quilt.Controls as C

// Consistent page header. Anything declared inside lands in the right-aligned
// action row.
//
// A page opened inside a tab sets `showBack` and gets the same leading arrow,
// in the same place, that DetailHero gives the artist, album and playlist
// pages — so going up a level is one control wherever you are.
Item {
    id: root
    readonly property S.ThemeInstance theme: S.ThemeScope.instance

    property string title: ""
    property string subtitle: ""
    property int sideMargin: theme.metrics.spacingHuge
    property bool showBack: false
    // A live panel has its title and its history in its heading.
    readonly property bool bare: !!root.Window.window?.workspace
    readonly property bool hasBack: showBack && !bare
    // Names where the arrow goes, not just that it goes back.
    property string backTooltip: "Back"

    signal backRequested()

    default property alias actions: actionRow.data

    implicitHeight: 74

    C.IconButton {
        id: backButton
        objectName: "viewHeaderBack"
        visible: root.hasBack
        anchors.left: parent.left
        anchors.leftMargin: theme.metrics.spacingLarge
        anchors.verticalCenter: parent.verticalCenter
        iconName: "chevron-left"
        implicitWidth: 34
        implicitHeight: implicitWidth
        tip: root.backTooltip
        Accessible.role: Accessible.Button
        Accessible.name: root.backTooltip
        onClicked: root.backRequested()
    }

    Column {
        anchors.left: root.hasBack ? backButton.right : parent.left
        anchors.leftMargin: root.hasBack ? theme.metrics.spacingSmall : root.sideMargin
        anchors.right: actionRow.left
        anchors.rightMargin: theme.metrics.spacing
        anchors.verticalCenter: parent.verticalCenter
        spacing: 3

        C.Label {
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
            width: parent.width
            text: root.subtitle
            visible: text !== ""
            elide: Text.ElideRight
            textStyle: "meta"
        }
    }

    Row {
        id: actionRow
        anchors.right: parent.right
        anchors.rightMargin: root.sideMargin
        anchors.verticalCenter: parent.verticalCenter
        spacing: theme.metrics.spacingSmall
    }
}
