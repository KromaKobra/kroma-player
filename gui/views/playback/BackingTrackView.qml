import QtQuick
import Quilt.Style as S
import Quilt.Controls as C
import QtQuick.Controls
import App
import "../../components/controls"

// Backing tracks, made here. Not in the navigation rail: you arrive by asking
// for an instrumental that does not exist yet — the mic button in the transport,
// or "Generate backing track" on a selection — and leave when it does.
//
// The work is done by whichever enabled plugin makes backing tracks; this page
// is only the queue. It names the plugin, shows what the plugin says about
// being ready, and degrades to an explanation when no plugin is on.
Item {
    id: root
    readonly property S.ThemeInstance theme: S.ThemeScope.instance

    property bool active: false

    // Too narrow for words and buttons side by side, the buttons go underneath.
    readonly property bool narrow: width < 480

    // Back out to wherever the user came from.
    signal done()
    // The answer to "not set up" is nearly always in Settings → Plugins, and
    // where that is belongs to the window, not to this page.
    signal settingsRequested()

    onActiveChanged: if (active) backingVM.checkStatusIfNeeded()

    Connections {
        target: backingVM
        function onError_occurred(message) { toast.show(message, true) }
        function onBatch_finished() {
            if (backingVM.succeededCount > 0)
                toast.show(Fmt.count(backingVM.succeededCount, "backing track")
                           + " ready", false)
        }
    }

    // ------------------------------------------------------------------ head

    ViewHeader {
        id: header
        anchors.top: parent.top
        anchors.left: parent.left
        anchors.right: parent.right
        title: "Backing tracks"
        subtitle: backingVM.jobCount > 0
                  ? backingVM.completedCount + " of " + backingVM.jobCount + " done"
                  : "Make an instrumental of any track in your library"

        C.Button {
            text: "Back"
            iconName: "chevron-down"
            flat: true
            onClicked: root.done()
        }
    }

    // ---------------------------------------------------------------- status

    // Who makes them, and whether it is ready to — in the plugin's own words.
    // This is the one place the "nothing is set up" story gets told.
    S.Part {
        name: "card"
        kind: S.Part.Panel
        theme: S.ThemeScope.instance
        id: statusCard
        objectName: "backingStatusCard"
        anchors.top: header.bottom
        anchors.left: parent.left
        anchors.right: parent.right
        anchors.leftMargin: header.sideMargin
        anchors.rightMargin: header.sideMargin
        height: (root.narrow ? statusBody.height : statusColumn.implicitHeight) + theme.metrics.spacing * 2

        CardBody {
            id: statusBody
            narrow: root.narrow

            Column {
                id: statusColumn
                width: parent.width - (root.narrow ? 0 : statusActions.width + parent.spacing)
                spacing: 4

                C.Label {
                    text: "MADE BY"
                    visible: backingVM.available
                    color: theme.palette.textTertiary
                    textStyle: "micro"
                    font.weight: Font.DemiBold
                    font.letterSpacing: 0.8
                }

                C.Label {
                    width: parent.width
                    elide: Text.ElideRight
                    visible: backingVM.available
                    text: backingVM.makerName
                    textStyle: "bodyStrong"
                }

                C.Label {
                    objectName: "backingStatusText"
                    width: parent.width
                    wrapMode: Text.WordWrap
                    color: !backingVM.available || backingVM.isCheckingStatus
                           || backingVM.statusReady || backingVM.status === ""
                           ? theme.palette.textTertiary : theme.palette.error
                    textStyle: "small"
                    text: {
                        if (!backingVM.available)
                            return "No enabled plugin makes backing tracks. Install or "
                                 + "turn one on in Settings → Plugins."
                        if (backingVM.isCheckingStatus)
                            return "Checking…"
                        if (backingVM.status !== "")
                            return backingVM.status
                        return backingVM.statusReady ? "Ready" : ""
                    }
                    visible: text !== ""
                }
            }

            Grid {
                id: statusActions
                // A column with nothing in it would still have its gap.
                columns: root.width < 340 ? 1 : Math.max(1, visibleChildren.length)
                spacing: theme.metrics.spacingSmall

                C.Button {
                    text: "Check again"
                    flat: true
                    visible: backingVM.available
                    enabled: !backingVM.isCheckingStatus
                    onClicked: backingVM.checkStatus()
                }
                C.Button {
                    objectName: "backingPluginSettings"
                    text: "Plugin settings"
                    iconName: "settings"
                    flat: true
                    onClicked: root.settingsRequested()
                }
            }
        }
    }

    // What a card says, and its buttons: beside it, or under it where that is too narrow.
    component CardBody: Grid {
        property bool narrow: false
        x: spacing
        y: Math.floor((parent.height - height) / 2)
        width: parent.width - 2 * x
        columns: narrow ? 1 : 2
        spacing: S.ThemeScope.instance.metrics.spacing
        verticalItemAlignment: Grid.AlignVCenter
    }

    // -------------------------------------------------------------- progress

    S.Part {
        name: "card"
        kind: S.Part.Panel
        theme: S.ThemeScope.instance
        id: progressStrip
        anchors.top: statusCard.bottom
        anchors.topMargin: theme.metrics.spacingSmall
        anchors.left: parent.left
        anchors.right: parent.right
        anchors.leftMargin: header.sideMargin
        anchors.rightMargin: header.sideMargin
        height: root.narrow ? progressBody.height + theme.metrics.spacing * 2 : 56

        CardBody {
            id: progressBody
            narrow: root.narrow

            Column {
                width: parent.width - (root.narrow ? 0 : actions.width + parent.spacing)
                spacing: 2

                C.Label {
                    width: parent.width
                    elide: Text.ElideRight
                    textStyle: "bodyStrong"
                    text: backingVM.isRunning
                          ? backingVM.activeTitle
                          : (backingVM.jobCount === 0
                             ? "Nothing queued"
                             : Fmt.count(backingVM.jobCount, "track") + " queued")
                }

                C.Label {
                    width: parent.width
                    elide: Text.ElideRight
                    textStyle: "meta"
                    text: backingVM.isRunning
                          ? (backingVM.activeStage + " · " + backingVM.activeProgress + "%")
                          : (backingVM.failedCount > 0
                             ? Fmt.count(backingVM.failedCount, "failure")
                             : "")
                    visible: text !== ""
                }
            }

            Grid {
                id: actions
                columns: root.width < 340 ? 1 : Math.max(1, visibleChildren.length)
                spacing: theme.metrics.spacingSmall

                C.Button {
                    objectName: "backingGenerateButton"
                    text: "Generate"
                    iconName: "sparkle"
                    primary: true
                    visible: !backingVM.isRunning
                    enabled: backingVM.available && backingVM.jobCount > 0
                                   && backingVM.completedCount < backingVM.jobCount
                    onClicked: backingVM.generate()
                }
                C.Button {
                    text: "Cancel"
                    flat: true
                    visible: backingVM.isRunning
                    onClicked: backingVM.cancel()
                }
                C.Button {
                    text: "Clear"
                    flat: true
                    visible: !backingVM.isRunning && backingVM.completedCount > 0
                    onClicked: backingVM.clearFinished()
                }
            }
        }

        // Batch progress along the bottom edge: whole tracks done, plus the
        // fraction of the one running, so it advances continuously rather than
        // jumping once per track.
        Rectangle {
            anchors.left: parent.left
            anchors.bottom: parent.bottom
            anchors.margins: 1
            height: 2
            radius: 1
            color: theme.palette.accent
            visible: backingVM.jobCount > 0
            width: {
                if (backingVM.jobCount === 0)
                    return 0
                var whole = backingVM.completedCount
                var partial = backingVM.isRunning
                              ? backingVM.activeProgress / 100 : 0
                return (parent.width - 2) * Math.min(
                    1, (whole + partial) / backingVM.jobCount)
            }
            Behavior on width { NumberAnimation { duration: theme.motion.duration } }
        }
    }

    // ------------------------------------------------------------------ jobs

    ListView {
        id: jobList
        maximumFlickVelocity: 6000
        flickDeceleration: 3000
        ScrollGesture { target: jobList }
        anchors.top: progressStrip.bottom
        anchors.topMargin: theme.metrics.spacing
        anchors.left: parent.left
        anchors.right: parent.right
        anchors.bottom: parent.bottom
        anchors.leftMargin: header.sideMargin
        anchors.rightMargin: header.sideMargin
        clip: true
        spacing: 2
        model: backingVM

        ScrollBar.vertical: PaneScrollBar {
            parent: jobList.parent
            anchors.top: jobList.top
            anchors.bottom: jobList.bottom
            anchors.right: parent.right
            visible: jobList.visible && needed
        }

        delegate: S.Part {
            id: jobRow
            required property int trackId
            required property string title
            required property string artist
            required property string state
            required property int progress
            required property string message

            width: jobList.width
            height: 52
            name: "listRow"
            kind: S.Part.Item
            theme: S.ThemeScope.instance
            hovered: rowMouse.containsMouse
            // Finished work recedes; what is still to come stays legible.
            opacity: (state === "done" || state === "cancelled") ? 0.55 : 1

            S.Icon {
                theme: S.ThemeScope.instance
                id: stateIcon
                anchors.left: parent.left
                anchors.leftMargin: 12
                anchors.verticalCenter: parent.verticalCenter
                size: 17
                name: jobRow.state === "done" ? "check"
                    : jobRow.state === "failed" ? "x"
                    : jobRow.state === "cancelled" ? "x"
                    : jobRow.state === "running" ? "sparkle" : "clock"
                color: jobRow.state === "done" ? theme.palette.accent
                     : jobRow.state === "failed" ? theme.palette.error
                     : jobRow.state === "running" ? theme.palette.accent : theme.palette.textTertiary
            }

            Column {
                anchors.left: stateIcon.right
                anchors.leftMargin: theme.metrics.spacing
                anchors.right: removeButton.left
                anchors.rightMargin: theme.metrics.spacingSmall
                anchors.verticalCenter: parent.verticalCenter
                spacing: 2

                C.Label {
                    width: parent.width
                    text: jobRow.title
                    elide: Text.ElideRight
                    textStyle: "body"
                }

                C.Label {
                    width: parent.width
                    elide: Text.ElideRight
                    text: {
                        if (jobRow.state === "running")
                            return jobRow.message + " · " + jobRow.progress + "%"
                        if (jobRow.state === "failed")
                            return jobRow.message
                        if (jobRow.state === "done")
                            return "Backing track ready"
                        if (jobRow.state === "cancelled")
                            return "Cancelled"
                        return jobRow.artist
                    }
                    color: jobRow.state === "failed" ? theme.palette.error : theme.palette.textTertiary
                    textStyle: "fine"
                }
            }

            C.IconButton {
                id: removeButton
                anchors.right: parent.right
                anchors.rightMargin: 8
                anchors.verticalCenter: parent.verticalCenter
                iconName: "x"
                implicitWidth: 26
                implicitHeight: implicitWidth
                // The running job leaves through Cancel, not by being deleted
                // out from under itself.
                visible: jobRow.state !== "running"
                tip: "Remove"
                onClicked: backingVM.removeJob(jobRow.trackId)
            }

            MouseArea {
                id: rowMouse
                anchors.fill: parent
                anchors.rightMargin: 40
                hoverEnabled: true
            }

            // Per-row progress, hairline along the bottom.
            Rectangle {
                anchors.left: parent.left
                anchors.bottom: parent.bottom
                height: 2
                radius: 1
                color: theme.palette.accent
                visible: jobRow.state === "running"
                width: parent.width * jobRow.progress / 100
                Behavior on width { NumberAnimation { duration: theme.motion.duration } }
            }
        }

        // Empty state.
        Column {
            anchors.centerIn: parent
            spacing: theme.metrics.spacingSmall
            visible: backingVM.jobCount === 0

            EmptyGlyph {
                anchors.horizontalCenter: parent.horizontalCenter
                name: "mic"
            }
            C.Label {
                width: Math.min(implicitWidth, jobList.width)
                anchors.horizontalCenter: parent.horizontalCenter
                horizontalAlignment: Text.AlignHCenter
                wrapMode: Text.WordWrap
                text: "Nothing queued — pick tracks and choose "
                    + "“Generate backing track”"
                textStyle: "tertiary"
            }
        }
    }

    Toast { id: toast }
}
