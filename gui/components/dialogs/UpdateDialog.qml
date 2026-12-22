import QtQuick
import Quilt.Style as S
import Quilt.Controls as C
import QtQuick.Controls
import App
import "../controls"

// A newer Kroma Player: what it is, the advice to back up first, and one button
// that downloads, installs and restarts.
//
// Opened by main.qml when the launch check finds a release, and at startup when
// the previous launch handed off an update that did not take. Everything it
// shows is updatesVM's; the only thing it owns is when it is on screen. "Back up
// first" is raised rather than handled, because the backup dialog lives on the
// Library page and the window is what can go there and come back.
//
// While the download runs it stays put — no click-outside, no Escape — because
// a card that vanishes mid-download reads as a cancel that did not happen, and
// the restart at the end of it would then arrive out of nowhere.
Popup {
    id: root
    readonly property S.ThemeInstance theme: S.ThemeScope.instance
    objectName: "updateDialog"

    // Asked for from the backup card. main.qml takes the user to the backup and
    // brings this back afterwards.
    signal backupRequested()

    readonly property bool hasUpdates: typeof updatesVM !== "undefined"
    readonly property string phase: hasUpdates ? updatesVM.phase : "idle"
    readonly property bool available: hasUpdates && updatesVM.updateAvailable
    readonly property bool failed: hasUpdates && updatesVM.lastUpdateFailed
    readonly property bool downloading: phase === "downloading"
    readonly property bool applying: phase === "applying"
    readonly property bool manual: phase === "manual"
    readonly property bool busy: hasUpdates && updatesVM.isBusy

    property string _error: ""

    function openDialog() {
        _error = ""
        open()
    }

    modal: true
    dim: true
    padding: 0
    closePolicy: (downloading || applying)
                 ? Popup.NoAutoClose
                 : (Popup.CloseOnEscape | Popup.CloseOnPressOutside)

    parent: Overlay.overlay
    anchors.centerIn: parent
    width: 540

    enter: Transition {
        ParallelAnimation {
            NumberAnimation { property: "opacity"; from: 0; to: 1; duration: theme.motion.duration }
            NumberAnimation { property: "scale"; from: 0.94; to: 1
                              duration: theme.motion.duration; easing.type: theme.motion.easing }
        }
    }
    exit: Transition {
        NumberAnimation { property: "opacity"; from: 1; to: 0; duration: theme.motion.durationFast }
    }

    background: S.Part { name: "dialog"; kind: S.Part.Popup; theme: S.ThemeScope.instance }

    Connections {
        target: root.hasUpdates ? updatesVM : null
        // Inline while the card is up — the toast behind the dim would bury it.
        function onError_occurred(message) {
            if (root.visible)
                root._error = message
        }
        function onPhase_changed() {
            if (root.phase === "downloading")
                root._error = ""
        }
    }

    contentItem: Column {
        id: card
        spacing: theme.metrics.spacing
        topPadding: theme.metrics.spacingLarge
        bottomPadding: theme.metrics.spacingLarge
        leftPadding: theme.metrics.spacingLarge
        rightPadding: theme.metrics.spacingLarge

        // Column padding does not shrink its children, so anything that wants
        // to fill the card has to subtract it by hand.
        property real innerWidth: width - theme.metrics.spacingLarge * 2

        C.Label {
            width: card.innerWidth
            text: root.available
                  ? "Kroma Player " + updatesVM.latestVersion + " is available"
                  : (root.failed ? "The last update did not finish"
                                 : "Kroma Player is up to date")
            color: theme.palette.text
            textStyle: "heading"
            font.weight: Font.DemiBold
            wrapMode: Text.WordWrap
        }

        C.Label {
            width: card.innerWidth
            visible: root.available
            text: root.hasUpdates
                  ? "You have " + updatesVM.currentVersion
                    + (updatesVM.downloadMb > 0
                       ? " · " + Math.round(updatesVM.downloadMb) + " MB download" : "")
                  : ""
            textStyle: "caption"
        }

        // ------------------------------------------------- the last attempt

        S.Part {
            name: "warningNotice"
            kind: S.Part.Panel
            theme: S.ThemeScope.instance
            width: card.innerWidth
            visible: root.failed
            height: failedColumn.implicitHeight + 20

            Column {
                id: failedColumn
                anchors.left: parent.left
                anchors.right: parent.right
                anchors.verticalCenter: parent.verticalCenter
                anchors.leftMargin: 12
                anchors.rightMargin: 12
                spacing: theme.metrics.spacingTiny

                C.Label {
                    width: parent.width
                    text: root.hasUpdates
                          ? "Kroma Player tried to update to " + updatesVM.failedVersion
                            + ", but this is still " + updatesVM.currentVersion
                            + ". Your library was not changed. The installer's log "
                            + "says what stopped it."
                          : ""
                    textStyle: "small"
                    lineHeight: 1.35
                    wrapMode: Text.WordWrap
                }
                C.Button {
                    objectName: "showInstallLogButton"
                    text: "Show install log"
                    iconName: "folder"
                    flat: true
                    onClicked: updatesVM.revealInstallLog()
                }
            }
        }

        // --------------------------------------------------- what is in it

        // The highlights only: the release body down to its first rule, as
        // Markdown. The rest is a link away.
        Item {
            width: card.innerWidth
            height: notesFlick.height
            visible: root.available && notesText.text !== ""

            Rectangle {
                anchors.fill: parent
                radius: theme.metrics.radius
                color: theme.palette.well
                border.width: 1
                border.color: theme.palette.border
            }

            Flickable {
                id: notesFlick
                maximumFlickVelocity: 6000
                flickDeceleration: 3000
                ScrollGesture { target: notesFlick }
                x: 12
                y: 10
                width: parent.width - 24
                height: Math.min(notesText.implicitHeight, 200) + 20
                contentHeight: notesText.implicitHeight + 20
                clip: true
                boundsBehavior: Flickable.StopAtBounds

                ScrollBar.vertical: PaneScrollBar {}

                C.Label {
                    id: notesText
                    width: parent.width - 10
                    text: root.hasUpdates ? updatesVM.releaseSummary : ""
                    textFormat: Text.MarkdownText
                    textStyle: "caption"
                    lineHeight: 1.3
                    wrapMode: Text.WordWrap
                    onLinkActivated: function (link) { Qt.openUrlExternally(link) }
                }
            }
        }

        C.Button {
            visible: root.available
            text: "Full release notes"
            flat: true
            onClicked: updatesVM.openReleasePage()
        }

        // ---------------------------------------------------------- back up
        // Always, not only before a migrating update: the advice costs one
        // card, and the one time it matters is not always the one the release
        // notes predicted.
        S.Part {
            name: "card"
            kind: S.Part.Panel
            theme: S.ThemeScope.instance
            width: card.innerWidth
            visible: root.available && !root.applying
            height: backupColumn.implicitHeight + 20

            Column {
                id: backupColumn
                anchors.left: parent.left
                anchors.right: parent.right
                anchors.verticalCenter: parent.verticalCenter
                anchors.leftMargin: 12
                anchors.rightMargin: 12
                spacing: theme.metrics.spacingTiny

                C.Label {
                    width: parent.width
                    text: "Back up your library before you update. A backup is "
                          + "your way back if anything goes wrong."
                    textStyle: "small"
                    lineHeight: 1.35
                    wrapMode: Text.WordWrap
                }
                C.Button {
                    objectName: "backupFirstButton"
                    text: "Back up first"
                    iconName: "folder"
                    enabled: !root.busy
                    onClicked: {
                        root.close()
                        root.backupRequested()
                    }
                }
            }
        }

        // The one-way door, said before the button rather than after it.
        C.Label {
            width: card.innerWidth
            visible: root.available && root.hasUpdates && updatesVM.willMigrate
            text: "This update upgrades how your library is stored. Older versions "
                  + "of Kroma Player will not be able to open it afterwards. Kroma "
                  + "Player saves a copy of the library database before upgrading "
                  + "it, but that copy does not include your music."
            color: theme.palette.warning
            textStyle: "small"
            lineHeight: 1.35
            wrapMode: Text.WordWrap
        }

        // -------------------------------------------------------- progress

        S.Part {
            name: "card"
            kind: S.Part.Panel
            theme: S.ThemeScope.instance
            width: card.innerWidth
            height: 46

            visible: root.downloading || root.applying

            C.Label {
                anchors.left: parent.left
                anchors.leftMargin: 12
                anchors.right: parent.right
                anchors.rightMargin: 12
                anchors.verticalCenter: parent.verticalCenter
                elide: Text.ElideRight
                text: root.applying
                      ? "Installing — Kroma Player will close and reopen in a moment"
                      : (root.hasUpdates && updatesVM.stage !== ""
                         ? updatesVM.stage : "Downloading")
                        + (root.hasUpdates ? "  " + updatesVM.progress + "%" : "")
                textStyle: "caption"
            }

            Rectangle {
                anchors.left: parent.left
                anchors.leftMargin: 1
                anchors.bottom: parent.bottom
                anchors.bottomMargin: 1
                height: 2
                radius: 1
                color: theme.palette.accent
                width: (parent.width - 2) * (root.applying ? 1
                       : Math.min(1, (root.hasUpdates ? updatesVM.progress : 0) / 100))

                Behavior on width { NumberAnimation { duration: theme.motion.duration } }
            }
        }

        C.Label {
            width: card.innerWidth
            visible: root.downloading && root.hasUpdates && updatesVM.installWhenReady
            text: "Kroma Player will restart to finish the update as soon as the "
                  + "download has been checked."
            textStyle: "meta"
            wrapMode: Text.WordWrap
        }

        // ---------------------------------------------------------- manual
        Column {
            width: card.innerWidth
            visible: root.manual
            spacing: theme.metrics.spacingTiny

            C.Label {
                width: parent.width
                text: "The update was downloaded and verified, but Kroma Player "
                      + "could not install it for you. Open the folder and run it "
                      + "yourself — your library is untouched."
                color: theme.palette.warning
                textStyle: "small"
                lineHeight: 1.35
                wrapMode: Text.WordWrap
            }
            C.Button {
                text: "Show the file"
                iconName: "folder"
                flat: true
                onClicked: updatesVM.revealDownload()
            }
        }

        C.Label {
            width: card.innerWidth
            visible: root._error !== ""
            text: root._error
            color: theme.palette.error
            textStyle: "small"
            wrapMode: Text.WordWrap
        }

        Item { width: 1; height: theme.metrics.spacingTiny }

        // --------------------------------------------------------- buttons
        Row {
            anchors.right: parent.right
            anchors.rightMargin: theme.metrics.spacingLarge
            spacing: theme.metrics.spacingSmall
            visible: !root.applying

            C.Button {
                objectName: "skipVersionButton"
                text: "Skip this version"
                flat: true
                visible: root.available && !root.downloading && !root.manual
                onClicked: {
                    updatesVM.skipThisVersion()
                    root.close()
                }
            }

            // Cancel while a download runs; otherwise put this away. "Later"
            // also stops reporting a failed update — Escape does not, so it is
            // shown again next launch to anyone who did not read it.
            C.Button {
                objectName: "laterButton"
                text: root.downloading ? "Cancel" : (root.available ? "Later" : "Close")
                flat: true
                onClicked: {
                    if (root.downloading) {
                        updatesVM.cancel()
                        return
                    }
                    if (root.failed)
                        updatesVM.dismissUpdateFailure()
                    root.close()
                }
            }

            C.Button {
                objectName: "checkAgainButton"
                text: "Check again"
                primary: true
                visible: !root.available && root.failed
                enabled: !root.busy
                onClicked: updatesVM.check()
            }

            C.Button {
                objectName: "updateNowButton"
                text: "Update and restart"
                primary: true
                visible: root.available && !root.manual
                enabled: !root.busy
                onClicked: {
                    root._error = ""
                    updatesVM.updateNow()
                }
            }
        }
    }
}
