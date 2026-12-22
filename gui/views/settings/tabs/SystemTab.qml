import QtQuick
import Quilt.Style as S
import Quilt.Controls as C
import App
import "../../../components/controls"
import "../../../components/settings"
import "../../../components/dialogs"

// The machine Kroma is running on: whether Kroma itself is current, and whether
// the programs it and its plugins need but do not ship are installed.
SettingsPane {
    id: pane
    title: "System"
    description: "Keep Kroma and its supporting tools ready to play."

    readonly property bool hasUpdates: typeof updatesVM !== "undefined"

    // "Back up first" opens the shared backup dialog and returns to the update.
    signal backupRequested()

    // Every program worth checking, as the backend lists them: ffmpeg, which
    // Kroma needs itself, then whatever the enabled plugins need.
    readonly property var programs:
        typeof dependenciesVM !== "undefined" ? dependenciesVM.programs : []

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
        if (typeof dependenciesVM !== "undefined")
            dependenciesVM.refresh()
        // Eligibility and the last-checked stamp, both read off this machine.
        // Deliberately *not* a check: firing one here would put a network
        // request behind every visit to this tab. Automatic checks belong to
        // launch and the 24 h gate, and the button below belongs to the user.
        if (pane.hasUpdates)
            updatesVM.refresh()
    }

    Connections {
        target: pane.hasUpdates ? updatesVM : null
        function onError_occurred(message) { pane.notify(message, true) }
    }

    Connections {
        target: typeof activityVM !== "undefined" && typeof activityVM.diagnosticsEnabled !== "undefined" ? activityVM : null
        function onDiagnostic_report_copied() { pane.notify("Diagnostic report copied", false) }
    }

    // One external program: what it is for, whether it was found, and how to
    // get it. Three of these, identical apart from their text, so the shape is
    // written once.
    component DependencyRow: Column {
        id: depRow

        property string program: ""
        property string purpose: ""
        property bool found: false
        property string path: ""
        property string installCommand: ""
        property string version: ""
        property string minimumVersion: ""
        // Installed but older than something that needs it says it must be —
        // which for some programs fails as surely as being missing, with an
        // error that never mentions versions.
        property bool stale: false
        // Who needs it, by name. Shown when it is not Kroma itself, so a
        // program nobody remembers installing can be traced to its plugin.
        property var neededBy: []

        width: parent.width
        spacing: 4

        Row {
            spacing: theme.metrics.spacingSmall

            C.Label {
                anchors.verticalCenter: parent.verticalCenter
                text: depRow.program
                textStyle: "body"
            }
            C.Label {
                anchors.verticalCenter: parent.verticalCenter
                text: !depRow.found ? "Not found"
                    : depRow.stale ? "Out of date"
                    : "Installed"
                color: depRow.found && !depRow.stale ? theme.palette.success : theme.palette.warning
                textStyle: "fine"
            }
            C.Label {
                anchors.verticalCenter: parent.verticalCenter
                visible: depRow.found && depRow.version !== ""
                text: depRow.version
                color: theme.palette.textTertiary
                textStyle: "fine"
            }
        }

        C.Label {
            width: parent.width
            wrapMode: Text.WordWrap
            visible: text !== ""
            text: {
                var needs = (depRow.neededBy || []).filter(function (n) {
                    return n !== "Kroma Player"
                })
                var who = needs.length > 0 ? "Needed by " + needs.join(", ") + ". " : ""
                return who + depRow.purpose
            }
            color: theme.palette.textTertiary
            textStyle: "fine"
        }

        C.Label {
            width: parent.width
            wrapMode: Text.WordWrap
            visible: depRow.found && depRow.stale
            text: "This version is too old to work. Update it (with its own "
                + "updater, or your package manager); "
                + depRow.minimumVersion + " or newer is needed."
            color: theme.palette.warning
            textStyle: "fine"
        }

        // Where it was found, or the one command that installs it. Selectable
        // either way: a path is worth copying into a bug report, and a command
        // is worth pasting into a terminal.
        Rectangle {
            width: parent.width
            height: 34
            radius: theme.metrics.radius
            color: theme.palette.well
            border.width: 1
            border.color: theme.palette.border

            TextInput {
                anchors.left: parent.left
                anchors.leftMargin: 12
                anchors.right: parent.right
                anchors.rightMargin: 12
                anchors.verticalCenter: parent.verticalCenter
                text: depRow.found ? depRow.path
                    : (depRow.installCommand !== "" ? depRow.installCommand
                       : "Install " + depRow.program + " and make sure it is on PATH")
                readOnly: true
                selectByMouse: true
                color: depRow.found ? theme.palette.textSecondary : theme.palette.text
                font.family: depRow.found ? theme.type.fontFamily : "Consolas"
                font.pixelSize: theme.type.fontSizeSmall
            }
        }
    }

    // ================================================= kroma player
    // Whether this build is the current one, and one button to make it so.
    //
    // Every reference is guarded with `typeof updatesVM !== "undefined"` — the
    // property arrived in GUI API 11, and this package still has to load on a
    // backend that predates it. On such a backend the whole section is absent
    // rather than broken, which is the same bargain every other tab makes.
    SettingsGroup {
        title: "App updates"
        keywords: "version release upgrade backup"
        width: parent.width
        spacing: theme.metrics.spacingSmall
        visible: pane.hasUpdates
        searchAvailable: pane.hasUpdates

        // Always, whatever else is on screen. The version is the first thing
        // any bug report needs, and once there is an updater it is the number
        // the whole section turns on.
        C.Label {
            width: parent.width
            text: "Version " + (pane.hasUpdates ? updatesVM.currentVersion : "")
                + (pane.hasUpdates && updatesVM.lastChecked !== ""
                   ? " — last checked " + updatesVM.lastChecked : "")
            textStyle: "caption"
        }

        // ---------------------------------------------------- not updatable
        // A sentence rather than a button that could not work. Running from
        // source, managed by a package manager, a portable copy, or switched
        // off for this build — four situations, one of which is somebody
        // else's job and three of which the user can act on.
        C.Label {
            width: parent.width
            wrapMode: Text.WordWrap
            lineHeight: 1.45
            visible: pane.hasUpdates && !updatesVM.eligible
            text: pane.hasUpdates ? updatesVM.ineligibleReason : ""
            textStyle: "caption"
        }

        C.Button {
            text: "Releases on GitHub"
            flat: true
            visible: pane.hasUpdates && !updatesVM.eligible
            onClicked: updatesVM.openReleasePage()
        }

        // -------------------------------------------- the last update failed
        Column {
            width: parent.width
            spacing: theme.metrics.spacingTiny
            visible: pane.hasUpdates && updatesVM.lastUpdateFailed

            C.Label {
                width: parent.width
                wrapMode: Text.WordWrap
                lineHeight: 1.45
                text: pane.hasUpdates
                      ? "The update to " + updatesVM.failedVersion + " did not finish, "
                        + "so this is still " + updatesVM.currentVersion + ". Your "
                        + "library was not changed. The installer's log says why."
                      : ""
                color: theme.palette.warning
                textStyle: "small"
            }

            Row {
                spacing: theme.metrics.spacingSmall

                C.Button {
                    text: "Show install log"
                    iconName: "folder"
                    flat: true
                    onClicked: updatesVM.revealInstallLog()
                }
                C.Button {
                    text: "Dismiss"
                    flat: true
                    onClicked: updatesVM.dismissUpdateFailure()
                }
            }
        }

        // ------------------------------------------------------- up to date
        C.Label {
            width: parent.width
            visible: pane.hasUpdates && updatesVM.eligible
                     && updatesVM.phase === "up_to_date"
            text: "Kroma Player is up to date."
            color: theme.palette.success
            textStyle: "small"
        }

        // ------------------------------------------------------- an update
        Column {
            width: parent.width
            spacing: theme.metrics.spacingSmall
            visible: pane.hasUpdates && updatesVM.eligible && updatesVM.updateAvailable

            C.Label {
                width: parent.width
                text: "Kroma Player " + (pane.hasUpdates ? updatesVM.latestVersion : "")
                    + " is available"
                    + (pane.hasUpdates && updatesVM.downloadMb > 0
                       ? " (" + Math.round(updatesVM.downloadMb) + " MB)" : "")
                textStyle: "body"
                font.weight: Font.Medium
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
                        text: pane.hasUpdates ? updatesVM.releaseSummary : ""
                        textStyle: "caption"
                        onLinkActivated: function (link) { Qt.openUrlExternally(link) }
                    }
                }
            }

            // Before every update, not only a migrating one: the advice costs a
            // line, and the time it matters is not always the one the release
            // notes predicted.
            Row {
                width: parent.width
                spacing: theme.metrics.spacingSmall

                C.Label {
                    width: parent.width - backupFirst.width - theme.metrics.spacingSmall
                    anchors.verticalCenter: parent.verticalCenter
                    wrapMode: Text.WordWrap
                    text: "Back up your library before you update — it is your "
                        + "way back if anything goes wrong."
                    textStyle: "caption"
                }
                C.Button {
                    id: backupFirst
                    anchors.verticalCenter: parent.verticalCenter
                    text: "Back up first"
                    iconName: "folder"
                    enabled: pane.hasUpdates && !updatesVM.isBusy
                    onClicked: pane.backupRequested()
                }
            }

            // The one-way door, said before the button rather than after it.
            // Once the library is migrated — its layout or its database — every
            // older build refuses to open it.
            C.Label {
                width: parent.width
                wrapMode: Text.WordWrap
                lineHeight: 1.45
                visible: pane.hasUpdates && updatesVM.willMigrate
                text: "This update upgrades how your library is stored. Older "
                    + "versions of Kroma Player will not be able to open it "
                    + "afterwards. A copy of the library database is saved before "
                    + "the upgrade, but it does not include your music."
                color: theme.palette.warning
                textStyle: "fine"
            }

            Row {
                spacing: theme.metrics.spacingSmall

                // One button for the whole thing: download, check, install,
                // restart. Pressed during a download it is not offered — the
                // download already knows.
                C.Button {
                    objectName: "systemUpdateNowButton"
                    text: "Update and restart"
                    primary: true
                    enabled: pane.hasUpdates && !updatesVM.isBusy
                    onClicked: updatesVM.updateNow()
                }

                C.Button {
                    text: "Skip this version"
                    flat: true
                    enabled: pane.hasUpdates && !updatesVM.isBusy
                    onClicked: updatesVM.skipThisVersion()
                }

                C.Button {
                    text: "Release notes"
                    flat: true
                    onClicked: updatesVM.openReleasePage()
                }
            }
        }

        // ------------------------------------------------------ downloading
        S.Part {
            name: "card"
            kind: S.Part.Panel
            theme: S.ThemeScope.instance
            width: parent.width
            height: 46

            visible: pane.hasUpdates && updatesVM.phase === "downloading"

            C.Label {
                anchors.left: parent.left
                anchors.leftMargin: 12
                anchors.right: parent.right
                anchors.rightMargin: 12
                anchors.verticalCenter: parent.verticalCenter
                elide: Text.ElideRight
                text: (pane.hasUpdates && updatesVM.stage !== ""
                       ? updatesVM.stage : "Downloading")
                      + (pane.hasUpdates ? "  " + updatesVM.progress + "%" : "")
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
                width: (parent.width - 2)
                       * Math.min(1, (pane.hasUpdates ? updatesVM.progress : 0) / 100)

                Behavior on width { NumberAnimation { duration: theme.motion.duration } }
            }
        }

        C.Label {
            width: parent.width
            wrapMode: Text.WordWrap
            visible: pane.hasUpdates && updatesVM.phase === "downloading"
                     && updatesVM.installWhenReady
            text: "Kroma Player will restart to finish the update as soon as the "
                + "download has been checked."
            color: theme.palette.textTertiary
            textStyle: "fine"
        }

        C.Button {
            text: "Cancel"
            flat: true
            visible: pane.hasUpdates && updatesVM.phase === "downloading"
            onClicked: updatesVM.cancel()
        }

        // ----------------------------------------------------------- manual
        // A verified update that could not be installed automatically. The file
        // is on disk and it is known good, so say where it is rather than
        // throwing it away.
        Column {
            width: parent.width
            spacing: theme.metrics.spacingSmall
            visible: pane.hasUpdates && updatesVM.phase === "manual"

            C.Label {
                width: parent.width
                wrapMode: Text.WordWrap
                lineHeight: 1.45
                text: "The update was downloaded and verified, but Kroma Player "
                    + "could not install it for you. Open the folder and run it "
                    + "yourself — everything in your library is untouched."
                color: theme.palette.warning
                textStyle: "small"
            }

            C.Button {
                text: "Show the file"
                flat: true
                onClicked: updatesVM.revealDownload()
            }
        }

        // ----------------------------------------------------- the controls
        Item { width: 1; height: theme.metrics.spacingTiny }

        C.Button {
            text: "Check for updates"
            iconName: "sort"
            flat: true
            visible: pane.hasUpdates && updatesVM.eligible
            enabled: pane.hasUpdates && !updatesVM.isBusy
            onClicked: updatesVM.check()
        }

        ToggleSwitch {
            width: parent.width
            visible: pane.hasUpdates && updatesVM.eligible
            label: "Check for updates at launch"
            description: "Once a day at most, and never more than a few "
                       + "kilobytes. Nothing is downloaded without asking you."
            checked: pane.hasUpdates && updatesVM.checkOnLaunch
            onToggled: function (value) { updatesVM.checkOnLaunch = value }
        }
    }

    Rectangle {
        width: parent.width
        height: 1
        color: theme.palette.border
        visible: pane.hasUpdates
    }

    SettingsGroup {
        title: "Diagnostics"
        keywords: "history log problems report privacy crash errors"
        width: parent.width
        visible: typeof activityVM !== "undefined" && typeof activityVM.diagnosticsEnabled !== "undefined"
        spacing: theme.metrics.spacingSmall

        ToggleSwitch {
            objectName: "diagnosticsEnabledToggle"
            width: parent.width
            label: "Keep a diagnostics log"
            description: "Keep recent problems on this computer. Independent of listening history; nothing is sent."
            checked: typeof activityVM !== "undefined" && activityVM.diagnosticsEnabled === true
            onToggled: function(value) { activityVM.diagnosticsEnabled = value }
        }
        C.Label {
            width: parent.width
            wrapMode: Text.WordWrap
            text: typeof activityVM !== "undefined" ? activityVM.status : ""
            color: theme.palette.textSecondary; textStyle: "small"
        }
        C.Label { textStyle: "title"; text: "RECENT PROBLEMS" }
        C.Label {
            text: "No recent problems recorded."
            visible: typeof activityVM !== "undefined" && activityVM.recentProblems !== undefined && activityVM.recentProblems.length === 0
            color: theme.palette.textTertiary; textStyle: "small"
        }
        Repeater {
            model: typeof activityVM !== "undefined" && activityVM.recentProblems !== undefined ? activityVM.recentProblems : []
            delegate: C.Label {
                required property var modelData
                width: parent.width
                wrapMode: Text.WordWrap
                text: new Date(modelData.at).toLocaleString() + " · " + modelData.kind
                    + (modelData.detail.error_type ? " · " + modelData.detail.error_type : "")
                    + (modelData.detail.plugin_id ? " · " + modelData.detail.plugin_id : "")
                    + (modelData.detail.outcome ? " · " + modelData.detail.outcome : "")
                    + (modelData.detail.message ? " · " + modelData.detail.message : "")
                color: theme.palette.textSecondary; textStyle: "small"
            }
        }
        Row {
            spacing: theme.metrics.spacingSmall
            C.Button {
                objectName: "copyDiagnosticReportButton"
                text: "Copy diagnostic report"
                flat: true
                onClicked: activityVM.copyDiagnosticReport()
            }
            C.Button {
                objectName: "clearDiagnosticsButton"
                text: "Clear diagnostics…"
                flat: true
                enabled: typeof activityVM !== "undefined" && activityVM.available && !activityVM.busy
                onClicked: clearDiagnosticsDialog.open()
            }
        }
        C.Label {
            width: parent.width
            text: typeof activityVM !== "undefined" ? activityVM.error : ""
            visible: text !== ""
            wrapMode: Text.WordWrap
            color: theme.palette.error; textStyle: "small"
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

    // ================================================= dependencies
    // None of these ship with Kroma Player, so on any given machine any of them
    // may be missing. Without this the news arrives as a failed import or a
    // refused export, which is a poor way to hear it.
    SettingsGroup {
        title: "Required programs"
        keywords: "ffmpeg ffprobe dependencies tools path install"
        width: parent.width
        spacing: theme.metrics.spacing

        // The tab holds two sections now, so both carry a heading — the note
        // that used to be here explained why a single-section tab has none.

        C.Label {
            width: parent.width
            wrapMode: Text.WordWrap
            text: pane.programs.length > 1
                  ? "These free programs are installed separately from Kroma "
                    + "Player. Everything else works without them."
                  : "One free program is installed separately from Kroma "
                    + "Player. Everything else works without it."
            textStyle: "caption"
        }

        Repeater {
            model: pane.programs
            delegate: DependencyRow {
                required property var modelData
                program: String(modelData.name || "")
                purpose: String(modelData.purpose || "")
                installCommand: String(modelData.install || "")
                found: modelData.available === true
                path: String(modelData.path || "")
                version: String(modelData.version || "")
                minimumVersion: String(modelData.minimumVersion || "")
                stale: modelData.stale === true
                neededBy: modelData.neededBy || []
            }
        }

        C.Label {
            width: parent.width
            wrapMode: Text.WordWrap
            lineHeight: 1.45
            // The failure everyone hits: PATH only reaches programs started
            // afterwards, and Explorer — which launched this one — keeps the
            // old one until it restarts.
            text: "Just installed one and it still says Not found? Sign out of "
                + "Windows and back in, then re-check. If you cannot change "
                + "PATH, put the .exe next to Kroma Player's own and it will "
                + "be found there."
            color: theme.palette.textTertiary
            textStyle: "fine"
        }

        C.Button {
            text: "Re-check"
            iconName: "sort"
            flat: true
            onClicked: {
                dependenciesVM.refresh()
                var missing = pane.missingDependencies()
                pane.notify(missing.length === 0
                            ? (pane.programs.length > 1 ? "All installed" : "Installed")
                            : "Still missing: " + missing.join(", "),
                            false)
            }
        }
    }

    Item { width: 1; height: theme.metrics.spacingLarge }
}
