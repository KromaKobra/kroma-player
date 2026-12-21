import QtQuick
import QtQuick.Controls
import Nocturne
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

    property bool active: false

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

        AppButton {
            anchors.verticalCenter: parent.verticalCenter
            text: "Back"
            iconName: "chevronDown"
            variant: "ghost"
            onClicked: root.done()
        }
    }

    // ---------------------------------------------------------------- status

    // Who makes them, and whether it is ready to — in the plugin's own words.
    // This is the one place the "nothing is set up" story gets told.
    Rectangle {
        id: statusCard
        objectName: "backingStatusCard"
        anchors.top: header.bottom
        anchors.left: parent.left
        anchors.right: parent.right
        anchors.leftMargin: Theme.gapXl
        anchors.rightMargin: Theme.gapXl
        height: statusColumn.implicitHeight + Theme.gap * 2
        radius: Theme.radius
        color: Theme.alpha(Theme.card, 0.72)
        border.width: 1
        border.color: Theme.line

        Column {
            id: statusColumn
            anchors.left: parent.left
            anchors.right: statusActions.left
            anchors.verticalCenter: parent.verticalCenter
            anchors.leftMargin: Theme.gap
            anchors.rightMargin: Theme.gap
            spacing: 4

            Text {
                text: "MADE BY"
                visible: backingVM.available
                color: Theme.faint
                font.family: Theme.fontFamily
                font.pixelSize: Theme.fzMicro
                font.weight: Font.DemiBold
                font.letterSpacing: 0.8
            }

            Text {
                width: parent.width
                elide: Text.ElideRight
                visible: backingVM.available
                text: backingVM.makerName
                color: Theme.text
                font.family: Theme.fontFamily
                font.pixelSize: Theme.fzBody
                font.weight: Font.DemiBold
            }

            Text {
                objectName: "backingStatusText"
                width: parent.width
                wrapMode: Text.WordWrap
                color: !backingVM.available || backingVM.isCheckingStatus
                       || backingVM.statusReady || backingVM.status === ""
                       ? Theme.faint : Theme.danger
                font.family: Theme.fontFamily
                font.pixelSize: Theme.fzSmall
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

        Row {
            id: statusActions
            anchors.right: parent.right
            anchors.rightMargin: Theme.gap
            anchors.verticalCenter: parent.verticalCenter
            spacing: Theme.gapSm

            AppButton {
                text: "Check again"
                variant: "ghost"
                fontSize: Theme.fzSmall
                visible: backingVM.available
                enabledAction: !backingVM.isCheckingStatus
                onClicked: backingVM.checkStatus()
            }
            AppButton {
                objectName: "backingPluginSettings"
                text: "Plugin settings"
                iconName: "settings"
                variant: "ghost"
                fontSize: Theme.fzSmall
                onClicked: root.settingsRequested()
            }
        }
    }

    // -------------------------------------------------------------- progress

    Rectangle {
        id: progressStrip
        anchors.top: statusCard.bottom
        anchors.topMargin: Theme.gapSm
        anchors.left: parent.left
        anchors.right: parent.right
        anchors.leftMargin: Theme.gapXl
        anchors.rightMargin: Theme.gapXl
        height: 56
        radius: Theme.radius
        color: Theme.alpha(Theme.card, 0.72)
        border.width: 1
        border.color: Theme.line

        Column {
            anchors.left: parent.left
            anchors.leftMargin: Theme.gap
            anchors.right: actions.left
            anchors.rightMargin: Theme.gap
            anchors.verticalCenter: parent.verticalCenter
            spacing: 2

            Text {
                width: parent.width
                elide: Text.ElideRight
                color: Theme.text
                font.family: Theme.fontFamily
                font.pixelSize: Theme.fzBody
                font.weight: Font.DemiBold
                text: backingVM.isRunning
                      ? backingVM.activeTitle
                      : (backingVM.jobCount === 0
                         ? "Nothing queued"
                         : Fmt.count(backingVM.jobCount, "track") + " queued")
            }

            Text {
                width: parent.width
                elide: Text.ElideRight
                color: Theme.faint
                font.family: Theme.fontFamily
                font.pixelSize: Theme.fzSmall
                text: backingVM.isRunning
                      ? (backingVM.activeStage + " · " + backingVM.activeProgress + "%")
                      : (backingVM.failedCount > 0
                         ? Fmt.count(backingVM.failedCount, "failure")
                         : "")
                visible: text !== ""
            }
        }

        Row {
            id: actions
            anchors.right: parent.right
            anchors.rightMargin: Theme.gap
            anchors.verticalCenter: parent.verticalCenter
            spacing: Theme.gapSm

            AppButton {
                objectName: "backingGenerateButton"
                text: "Generate"
                iconName: "sparkle"
                variant: "filled"
                visible: !backingVM.isRunning
                enabledAction: backingVM.available && backingVM.jobCount > 0
                               && backingVM.completedCount < backingVM.jobCount
                onClicked: backingVM.generate()
            }
            AppButton {
                text: "Cancel"
                variant: "ghost"
                visible: backingVM.isRunning
                onClicked: backingVM.cancel()
            }
            AppButton {
                text: "Clear"
                variant: "ghost"
                visible: !backingVM.isRunning && backingVM.completedCount > 0
                onClicked: backingVM.clearFinished()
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
            color: Theme.accent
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
            Behavior on width { NumberAnimation { duration: Theme.normal } }
        }
    }

    // ------------------------------------------------------------------ jobs

    ListView {
        id: jobList
        maximumFlickVelocity: 6000
        flickDeceleration: 3000
        ScrollGesture { target: jobList }
        anchors.top: progressStrip.bottom
        anchors.topMargin: Theme.gap
        anchors.left: parent.left
        anchors.right: parent.right
        anchors.bottom: parent.bottom
        anchors.leftMargin: Theme.gapXl
        anchors.rightMargin: Theme.gapXl
        clip: true
        spacing: 2
        model: backingVM

        ScrollBar.vertical: EdgeScrollBar {
            parent: jobList.parent
            anchors.top: jobList.top
            anchors.bottom: jobList.bottom
            anchors.right: parent.right
            visible: jobList.visible && needed
        }

        delegate: Rectangle {
            id: jobRow
            required property int trackId
            required property string title
            required property string artist
            required property string state
            required property int progress
            required property string message

            width: jobList.width
            height: 52
            radius: Theme.radiusSm
            color: rowMouse.containsMouse ? Theme.alpha(Theme.text, 0.04) : "transparent"
            // Finished work recedes; what is still to come stays legible.
            opacity: (state === "done" || state === "cancelled") ? 0.55 : 1

            Behavior on color { ColorAnimation { duration: Theme.fast } }

            Icon {
                id: stateIcon
                anchors.left: parent.left
                anchors.leftMargin: 12
                anchors.verticalCenter: parent.verticalCenter
                size: 17
                name: jobRow.state === "done" ? "check"
                    : jobRow.state === "failed" ? "x"
                    : jobRow.state === "cancelled" ? "x"
                    : jobRow.state === "running" ? "sparkle" : "clock"
                color: jobRow.state === "done" ? Theme.accent
                     : jobRow.state === "failed" ? Theme.danger
                     : jobRow.state === "running" ? Theme.accent : Theme.faint
            }

            Column {
                anchors.left: stateIcon.right
                anchors.leftMargin: Theme.gap
                anchors.right: removeButton.left
                anchors.rightMargin: Theme.gapSm
                anchors.verticalCenter: parent.verticalCenter
                spacing: 2

                Text {
                    width: parent.width
                    text: jobRow.title
                    elide: Text.ElideRight
                    color: Theme.text
                    font.family: Theme.fontFamily
                    font.pixelSize: Theme.fzBody
                }

                Text {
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
                    color: jobRow.state === "failed" ? Theme.danger : Theme.faint
                    font.family: Theme.fontFamily
                    font.pixelSize: Theme.fzTiny
                }
            }

            IconButton {
                id: removeButton
                anchors.right: parent.right
                anchors.rightMargin: 8
                anchors.verticalCenter: parent.verticalCenter
                icon: "x"
                iconSize: 14
                diameter: 26
                // The running job leaves through Cancel, not by being deleted
                // out from under itself.
                visible: jobRow.state !== "running"
                tooltip: "Remove"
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
                color: Theme.accent
                visible: jobRow.state === "running"
                width: parent.width * jobRow.progress / 100
                Behavior on width { NumberAnimation { duration: Theme.normal } }
            }
        }

        // Empty state.
        Column {
            anchors.centerIn: parent
            spacing: Theme.gapSm
            visible: backingVM.jobCount === 0

            Icon {
                anchors.horizontalCenter: parent.horizontalCenter
                name: "mic"
                size: 34
                color: Theme.alpha(Theme.text, 0.18)
            }
            Text {
                anchors.horizontalCenter: parent.horizontalCenter
                text: "Nothing queued — pick tracks and choose "
                    + "“Generate backing track”"
                color: Theme.faint
                font.family: Theme.fontFamily
                font.pixelSize: Theme.fzBody
            }
        }
    }

    Toast { id: toast }
}
