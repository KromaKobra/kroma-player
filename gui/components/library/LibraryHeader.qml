import QtQuick
import Quilt.Style as S
import Quilt.Controls as C
import QtQuick.Controls

// Shared library heading, summary and responsive action row.
Item {
    id: root
    readonly property S.ThemeInstance theme: S.ThemeScope.instance

    property string title: ""
    property string summary: ""
    property string actionPrefix: "library"
    property string collectionName: "Library"
    property string optionsObjectName: actionPrefix + "MoreButton"
    property bool showPlayback: false
    property bool canPlay: false
    property bool canShuffle: false
    property bool showSort: false
    property string primaryActionText: ""
    property string primaryActionIcon: "plus"
    // As ViewHeader.
    property int sideMargin: width < 420 ? theme.metrics.spacing : theme.metrics.spacingHuge
    readonly property alias optionsAnchor: moreButton
    readonly property alias sortAnchor: sortButton
    readonly property bool stacked: width - sideMargin * 2
                                    < heading.implicitWidth + actions.width + theme.metrics.spacingLarge

    signal playRequested()
    signal shuffleRequested()
    signal sortRequested()
    signal optionsRequested()
    signal primaryActionRequested()

    implicitHeight: theme.metrics.spacingLarge + heading.implicitHeight + theme.metrics.spacingHuge
                    + (stacked ? actions.height + theme.metrics.spacing : 0)

    Column {
        id: heading
        x: root.sideMargin
        y: theme.metrics.spacingLarge
        spacing: theme.metrics.spacingTiny

        C.Label {
            objectName: root.actionPrefix + "Title"
            text: root.title
            visible: !!root.Window.window && !root.Window.window.workspace
            color: theme.palette.text
            textStyle: "hero"
            font.weight: Font.Bold
            font.letterSpacing: -0.8
            Accessible.role: Accessible.Heading
        }

        C.Label {
            objectName: root.actionPrefix + "Summary"
            text: root.summary
            textStyle: "secondary"
        }
    }

    // Native controls provide Tab navigation, Space/Return activation and
    // accessible names. Press feedback is immediate, without an input delay.
    component HeaderButton: C.Button {
        id: button
        property string accessibleLabel: text
        styleName: primary ? "headerPrimary" : "headerButton"
        implicitHeight: text ? 40 : 36
        horizontalPadding: text ? 18 : 9
        anchors.verticalCenter: parent.verticalCenter
        Accessible.name: accessibleLabel
        S.ToolTip { text: button.accessibleLabel; visible: button.hovered && !button.text }
    }

    Row {
        id: actions
        objectName: root.actionPrefix + "Actions"
        x: root.stacked ? root.sideMargin : root.width - root.sideMargin - width
        y: root.stacked ? heading.y + heading.height + theme.metrics.spacing
                       : heading.y + heading.height - height
        spacing: theme.metrics.spacingSmall

        HeaderButton {
            objectName: root.actionPrefix + "PrimaryButton"
            visible: root.primaryActionText !== ""
            text: root.width < 280 ? "" : root.primaryActionText
            accessibleLabel: root.primaryActionText
            iconName: root.primaryActionIcon
            primary: true
            onClicked: root.primaryActionRequested()
        }
        HeaderButton {
            objectName: root.actionPrefix + "PlayButton"
            visible: root.showPlayback
            text: "Play"
            iconName: "play"
            primary: true
            accessibleLabel: "Play all songs"
            enabled: root.canPlay
            onClicked: root.playRequested()
        }
        HeaderButton {
            objectName: root.actionPrefix + "ShuffleButton"
            visible: root.showPlayback
            iconName: "shuffle"
            accessibleLabel: "Shuffle all songs"
            enabled: root.canShuffle
            onClicked: root.shuffleRequested()
        }
        HeaderButton {
            id: sortButton
            objectName: root.actionPrefix + "SortButton"
            visible: root.showSort
            iconName: "sort"
            accessibleLabel: "Sort " + root.title.toLowerCase()
            onClicked: root.sortRequested()
        }
        HeaderButton {
            id: moreButton
            objectName: root.optionsObjectName
            iconName: "more"
            accessibleLabel: root.collectionName + " view options"
            onClicked: root.optionsRequested()
        }
    }
}
