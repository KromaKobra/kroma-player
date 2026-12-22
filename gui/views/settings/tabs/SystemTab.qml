import QtQuick
import Quilt.Style as S
import Quilt.Controls as C
import App
import "../../../components/settings"
import "../../../components/dialogs"

// The machine Kroma is running on: whether Kroma itself is current, and whether
// the programs it and its plugins need but do not ship are installed.
SettingsPane {
    id: pane
    title: "System"

    // "Back up first" opens the shared backup dialog and returns to the update.
    signal backupRequested()

    // Every program worth checking, as the backend lists them: ffmpeg, which
    // Kroma needs itself, then whatever the enabled plugins need.
    readonly property var programs: dependenciesVM.programs

    // The Re-check toast's list.
    function missingDependencies() {
        var missing = []
        for (var i = 0; i < pane.programs.length; ++i) {
            if (!pane.programs[i].available)
                missing.push(pane.programs[i].name)
        }
        return missing
    }

    onActiveChanged: {
        if (!active)
            return
        // Cheap, and it means the page is never showing an answer from before
        // the user went off and installed something.
        dependenciesVM.refresh()
        // Eligibility and the last-checked stamp, both read off this machine.
        // Deliberately *not* a check: firing one here would put a network
        // request behind every visit to this tab. Automatic checks belong to
        // launch and the 24 h gate, and the button below belongs to the user.
        updatesVM.refresh()
    }

    Connections {
        target: updatesVM
        function onError_occurred(message) { pane.notify(message, true) }
    }

    Connections {
        target: activityVM
        function onDiagnostic_report_copied() { pane.notify("Diagnostic report copied", false) }
    }

    // ================================================= kroma player
    // Whether this build is the current one, and one button to make it so.
    SettingsGroup {
        label: "App updates"
        keywords: "upgrade release"
        width: parent.width

        // Always, whatever else is on screen. The version is the first thing
        // any bug report needs, and once there is an updater it is the number
        // the whole section turns on.
        SettingRow {
            width: parent.width
            label: "Version " + updatesVM.currentVersion
            // Not updatable, a sentence rather than a button that could not work.
            // Running from source, managed by a package manager, a portable copy,
            // or switched off for this build — four situations, one of which is
            // somebody else's job and three of which the user can act on.
            info: !updatesVM.eligible ? updatesVM.ineligibleReason
                : updatesVM.lastChecked !== "" ? "Last checked " + updatesVM.lastChecked + "." : ""
            controlWidth: 400
            Row {
                spacing: theme.metrics.spacing
                C.Button {
                    text: updatesVM.phase === "checking" ? "Checking…" : "Check for updates"
                    visible: updatesVM.eligible
                    enabled: !updatesVM.isBusy
                    onClicked: updatesVM.check()
                }
                C.Button {
                    text: "Releases on GitHub"
                    iconName: "external"
                    visible: !updatesVM.eligible
                    onClicked: updatesVM.openReleasePage()
                }
                C.Label {
                    anchors.verticalCenter: parent.verticalCenter
                    visible: updatesVM.eligible && updatesVM.phase === "up_to_date"
                    text: "Up to date"
                    textStyle: "successNote"
                }
            }
        }

        // -------------------------------------------- the last update failed
        Block {
            label: "Update failed"
            available: updatesVM.lastUpdateFailed

            C.Label {
                width: parent.width
                wrapMode: Text.WordWrap
                text: "The update to " + updatesVM.failedVersion + " did not finish, "
                      + "so this is still " + updatesVM.currentVersion + ". Your library was not changed."
                textStyle: "warningNote"
            }
            Row {
                spacing: theme.metrics.spacingSmall
                C.Button { text: "Show install log"; iconName: "folder"; onClicked: updatesVM.revealInstallLog() }
                C.Button { text: "Dismiss"; flat: true; onClicked: updatesVM.dismissUpdateFailure() }
            }
        }

        // ------------------------------------------------------- an update
        Block {
            label: "Update available"
            available: updatesVM.eligible && updatesVM.updateAvailable

            C.Label {
                width: parent.width
                text: "Kroma Player " + updatesVM.latestVersion + " is available"
                    + (updatesVM.downloadMb > 0
                       ? " (" + Math.round(updatesVM.downloadMb) + " MB)" : "")
                textStyle: "bodyStrong"
            }

            // The highlights — the release body down to its first rule — as
            // Markdown, with the whole thing a click away under "Release notes".
            Rectangle {
                width: parent.width
                height: Math.min(180, notesText.implicitHeight + 20)
                radius: theme.metrics.radius
                color: theme.palette.well
                border.width: 1
                border.color: theme.palette.border
                visible: notesText.text !== ""

                Flickable {
                    id: notesFlick
                    maximumFlickVelocity: 6000
                    flickDeceleration: 3000
                    ScrollGesture { target: notesFlick }
                    anchors.fill: parent
                    anchors.margins: 10
                    contentHeight: notesText.implicitHeight
                    clip: true
                    boundsBehavior: Flickable.StopAtBounds

                    C.Label {
                        id: notesText
                        width: parent.width
                        wrapMode: Text.WordWrap
                        textFormat: Text.MarkdownText
                        text: updatesVM.releaseSummary
                        textStyle: "caption"
                        onLinkActivated: function (link) { Qt.openUrlExternally(link) }
                    }
                }
            }

            // The one-way door, said before the button rather than after it.
            // Once the library is migrated — its layout or its database — every
            // older build refuses to open it.
            C.Label {
                width: parent.width
                wrapMode: Text.WordWrap
                visible: updatesVM.willMigrate
                text: "This update changes how your library is stored, and older versions "
                    + "will not be able to open it. A copy of the database is saved first, "
                    + "but not of your music."
                textStyle: "warningNote"
            }

            // Backing up is offered before every update, not only a migrating one:
            // the time it matters is not always the one the release notes predicted.
            Flow {
                width: parent.width
                spacing: theme.metrics.spacingSmall

                // One button for the whole thing: download, check, install,
                // restart. Pressed during a download it is not offered — the
                // download already knows.
                C.Button {
                    objectName: "systemUpdateNowButton"
                    text: "Update and restart"
                    primary: true
                    enabled: !updatesVM.isBusy
                    onClicked: updatesVM.updateNow()
                }
                C.Button {
                    text: "Back up first"
                    iconName: "folder"
                    enabled: !updatesVM.isBusy
                    onClicked: pane.backupRequested()
                    S.Tip { text: "Your way back if anything goes wrong"; shown: parent.hovered || parent.visualFocus }
                }
                C.Button {
                    text: "Release notes"
                    flat: true
                    onClicked: updatesVM.openReleasePage()
                }
                C.Button {
                    text: "Skip this version"
                    flat: true
                    enabled: !updatesVM.isBusy
                    onClicked: updatesVM.skipThisVersion()
                }
            }
        }

        // ------------------------------------------------------ downloading
        Block {
            label: "Downloading update"
            available: updatesVM.phase === "downloading"

            C.Label {
                width: parent.width
                elide: Text.ElideRight
                text: (updatesVM.stage !== "" ? updatesVM.stage : "Downloading") + "  " + updatesVM.progress + "%"
                      + (updatesVM.installWhenReady ? ". Kroma will restart when it is done." : "")
                font.features: ({ "tnum": 1 })
                textStyle: "caption"
            }
            C.ProgressBar { width: parent.width; from: 0; to: 100; value: updatesVM.progress }
            C.Button { text: "Cancel"; flat: true; onClicked: updatesVM.cancel() }
        }

        // ----------------------------------------------------------- manual
        // A verified update that could not be installed automatically. The file
        // is on disk and it is known good, so say where it is rather than
        // throwing it away.
        Block {
            label: "Update downloaded"
            available: updatesVM.phase === "manual"

            C.Label {
                width: parent.width
                wrapMode: Text.WordWrap
                text: "The update is downloaded and checked, but Kroma could not install it for "
                    + "you. Open the folder and run it yourself. Your library is untouched."
                textStyle: "warningNote"
            }
            C.Button { text: "Show the file"; iconName: "folder"; onClicked: updatesVM.revealDownload() }
        }

        ToggleSwitch {
            width: parent.width
            available: updatesVM.eligible
            label: "Check for updates at launch"
            info: "At most once a day, and only a few kilobytes. Nothing is downloaded without asking you."
            keywords: "automatic startup"
            checked: updatesVM.checkOnLaunch
            onToggled: value => updatesVM.checkOnLaunch = value
        }
    }

    // ================================================= dependencies
    // None of these ship with Kroma Player, so on any given machine any of them
    // may be missing. Without this the news arrives as a failed import or a
    // refused export, which is a poor way to hear it.
    SettingsGroup {
        label: "Required programs"
        info: "Free programs that are installed separately from Kroma. Everything that does not need them works without them."
        keywords: "dependencies tools path install"
        width: parent.width

        Repeater {
            model: pane.programs
            onItemAdded: pane.contentsChanged()
            onItemRemoved: pane.contentsChanged()
            delegate: ProgramRow {
                required property var modelData
                width: parent.width
                program: modelData
            }
        }

        SettingItem {
            label: "Re-check"
            keywords: "refresh again"
            width: parent.width
            implicitHeight: recheck.implicitHeight + 12
            Row {
                id: recheck
                y: 6
                spacing: theme.metrics.spacingTiny
                C.Button {
                    text: "Re-check"
                    onClicked: {
                        dependenciesVM.refresh()
                        var missing = pane.missingDependencies()
                        pane.notify(missing.length === 0
                                    ? (pane.programs.length > 1 ? "All installed" : "Installed")
                                    : "Still missing: " + missing.join(", "),
                                    false)
                    }
                }
                // The failure everyone hits: PATH only reaches programs started
                // afterwards, and Explorer — which launched this one — keeps the
                // old one until it restarts.
                InfoButton {
                    anchors.verticalCenter: parent.verticalCenter
                    visible: pane.missingDependencies().length > 0
                    about: "programs that are still not found"
                    text: "Just installed one? Sign out of Windows and back in, then re-check. If you "
                        + "cannot change PATH, put the .exe next to Kroma Player’s own."
                }
            }
        }
    }

    SettingsGroup {
        label: "Diagnostics"
        keywords: "problems report crash errors"
        width: parent.width
        description: activityVM.error

        ToggleSwitch {
            objectName: "diagnosticsEnabledToggle"
            width: parent.width
            label: "Keep a diagnostics log"
            info: "Notes recent problems on this computer. Nothing is sent, and your listening history is separate."
            keywords: "privacy errors"
            checked: activityVM.diagnosticsEnabled
            onToggled: value => activityVM.diagnosticsEnabled = value
        }
        SettingRow {
            width: parent.width
            label: "Recent problems"
            keywords: "errors failures"
            controlWidth: 480
            Column {
                width: parent.width
                topPadding: 9
                bottomPadding: 9
                spacing: theme.metrics.spacingTiny
                C.Label {
                    text: "None"
                    visible: activityVM.recentProblems.length === 0
                    textStyle: "meta"
                }
                Repeater {
                    model: activityVM.recentProblems
                    delegate: C.Label {
                        required property var modelData
                        width: parent.width
                        wrapMode: Text.WordWrap
                        text: new Date(modelData.at).toLocaleString() + " · " + modelData.kind
                            + (modelData.detail.error_type ? " · " + modelData.detail.error_type : "")
                            + (modelData.detail.plugin_id ? " · " + modelData.detail.plugin_id : "")
                            + (modelData.detail.outcome ? " · " + modelData.detail.outcome : "")
                            + (modelData.detail.message ? " · " + modelData.detail.message : "")
                        textStyle: "caption"
                    }
                }
            }
        }
        SettingItem {
            label: "Copy diagnostic report, clear diagnostics"
            width: parent.width
            implicitHeight: reports.implicitHeight + 12
            Flow {
                id: reports
                y: 6
                width: parent.width
                spacing: theme.metrics.spacingSmall
                C.Button {
                    objectName: "copyDiagnosticReportButton"
                    text: "Copy diagnostic report"
                    onClicked: activityVM.copyDiagnosticReport()
                }
                C.Button {
                    objectName: "clearDiagnosticsButton"
                    text: "Clear diagnostics…"
                    enabled: activityVM.available && !activityVM.busy
                    onClicked: clearDiagnosticsDialog.open()
                }
            }
        }
    }
    ConfirmDialog {
        id: clearDiagnosticsDialog
        title: "Clear diagnostics?"
        body: "Remove the diagnostics log and playback failure markers? Listening history is kept. This cannot be undone."
        confirmText: "Clear diagnostics"
        danger: true
        onConfirmed: activityVM.clearDiagnostics()
    }

    // Something to say, and what to do about it, among the settings.
    component Block: SettingItem {
        default property alias content: lines.data
        width: parent.width
        implicitHeight: lines.implicitHeight + 16
        Column {
            id: lines
            y: 8
            width: parent.width
            spacing: theme.metrics.spacingSmall
        }
    }

    // One external program: whether it was found, and how to get it if not. The
    // rest is behind the info button, because it only matters when it is missing.
    component ProgramRow: SettingRow {
        id: row
        property var program: ({})

        readonly property bool found: program.available === true
        // Installed but older than something that needs it says it must be —
        // which for some programs fails as surely as being missing, with an
        // error that never mentions versions.
        readonly property bool stale: program.stale === true
        readonly property string install: String(program.install || "")
        // Who needs it, by name. Said when it is not Kroma itself, so a
        // program nobody remembers installing can be traced to its plugin.
        readonly property string purpose: {
            var needs = (program.neededBy || []).filter(n => n !== "Kroma Player")
            return (needs.length > 0 ? "Needed by " + needs.join(", ") + ". " : "") + (program.purpose || "")
        }

        label: String(program.name || "")
        info: found ? [purpose, program.version, program.path].filter(s => s).join("\n\n") : ""
        description: !found ? purpose
            : stale ? "Too old to work. " + program.minimumVersion + " or newer is needed." : ""
        controlWidth: 480

        Column {
            width: parent.width
            Row {
                height: theme.metrics.controlHeight
                spacing: theme.metrics.spacingTiny
                C.Label {
                    anchors.verticalCenter: parent.verticalCenter
                    text: !row.found ? "Not found" : row.stale ? "Out of date" : "Installed"
                    textStyle: row.found && !row.stale ? "successNote" : "warningNote"
                }
                // Worth pasting into a bug report.
                C.IconButton {
                    anchors.verticalCenter: parent.verticalCenter
                    visible: row.found
                    iconName: "copy"
                    tip: "Copy path"
                    onClicked: {
                        C.Clipboard.copy(String(row.program.path || ""))
                        pane.notify("Path copied", false)
                    }
                }
            }
            // The one command that installs it, worth pasting into a terminal.
            Item {
                visible: !row.found && row.install !== ""
                width: parent.width
                height: theme.metrics.controlHeight
                C.TextField {
                    id: command
                    width: parent.width - copyCommand.width - theme.metrics.spacingTiny
                    leftPadding: 0
                    readOnly: true
                    text: row.install
                    Accessible.name: "How to install " + row.label
                }
                C.IconButton {
                    id: copyCommand
                    anchors.right: parent.right
                    iconName: "copy"
                    tip: "Copy command"
                    onClicked: {
                        C.Clipboard.copy(command.text)
                        pane.notify("Command copied", false)
                    }
                }
            }
            C.Label {
                visible: !row.found && row.install === ""
                width: parent.width
                bottomPadding: 8
                wrapMode: Text.WordWrap
                text: "Install " + row.label + " and make sure it is on PATH"
                textStyle: "secondary"
            }
        }
    }
}
