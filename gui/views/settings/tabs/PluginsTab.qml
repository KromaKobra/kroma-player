import QtQuick
import Quilt.Style as S
import Quilt.Controls as C
import QtQuick.Controls
import QtQuick.Dialogs
import "../../../components/dialogs"
import "../../../components/settings"

// What Kroma Player can do beyond the library on this computer: the plugins
// installed, which of them are on, and what each one is allowed to do.
//
// Everything here is read from `pluginsVM` and every change goes back through
// it — the tab decides nothing. Two rules the backend keeps and this page only
// shows:
//
//  * Installing does not turn anything on. That is a second, deliberate step,
//    and for a plugin with terms it is the step where they are read
//    (`consent_required`, answered by main.qml's ConsentDialog).
//  * Uninstalling takes the code and nothing else. The ids a plugin wrote, its
//    settings and the user's agreement all stay with the library, so a plugin
//    put back finds everything as it was. The confirmation says so, because
//    "uninstall" usually means the opposite.
SettingsPane {
    id: pane
    title: "Plugins"

    readonly property var plugins: pluginsVM.plugins

    // What a manifest's `declares` entries mean, said the way a person would
    // want to hear them before installing something.
    readonly property var declarationText: ({
        "network": "Connects to the internet",
        "runs-programs": "Runs programs installed on this computer",
        "files-outside-vault": "Reads or writes files outside your library"
    })

    function describeDeclarations(list) {
        return (list || []).map(function (d) {
            return pane.declarationText[d] || d
        })
    }

    // Who vouches for a plugin, by the package it was installed from.
    function describeTrust(trust) {
        return trust === "made" ? "Made by Kroma"
             : trust === "endorsed" ? "Endorsed by Kroma" : "Not checked by Kroma"
    }

    // "2 functions: QueueManager.advance, …", as one line however many there are.
    function describeChanges(names, one, many) {
        var all = names || []
        if (all.length === 0)
            return ""
        var more = all.length - 8
        return "\n• " + all.length + " " + (all.length === 1 ? one : many) + ": "
             + all.slice(0, 8).join(", ") + (more > 0 ? " and " + more + " more" : "")
    }

    // Which plugin setting the shared picker below is choosing for. One picker
    // for the whole pane, not one per card: storing a setting rebuilds every
    // card, and a dialog inside one would be destroyed inside its own
    // onAccepted.
    property string pathPluginId: ""
    property string pathKey: ""

    function choosePath(pluginId, setting) {
        pane.pathPluginId = String(pluginId)
        pane.pathKey = String(setting.key)
        if (setting.type === "folder") {
            settingFolderDialog.title = setting.label
            settingFolderDialog.open()
            return
        }
        var filters = (setting.filters || []).slice()
        filters.push("All files (*)")
        settingFileDialog.title = setting.label
        settingFileDialog.nameFilters = filters
        settingFileDialog.open()
    }

    onActiveChanged: if (active) pluginsVM.refresh()

    Connections {
        target: pluginsVM
        function onError_occurred(message) { pane.notify(message, true) }
        function onInstalled(id, version) {
            pane.notify("Installed — turn it on below to use it", false)
        }
    }

    // ============================================================ safe mode
    S.Part {
        name: "warningNotice"
        kind: S.Part.Panel
        theme: S.ThemeScope.instance
        width: parent.width
        visible: pluginsVM.safeMode
        height: visible ? safeText.implicitHeight + theme.metrics.spacing * 2 : 0

        C.Label {
            id: safeText
            anchors.fill: parent
            anchors.margins: theme.metrics.spacing
            wrapMode: Text.WordWrap
            text: "Safe mode: every plugin is off for this session, whatever is "
                + "set below. Start Kroma Player normally to use them again."
            textStyle: "small"
        }
    }

    // ================================== left out after a launch that failed
    S.Part {
        name: "warningNotice"
        kind: S.Part.Panel
        theme: S.ThemeScope.instance
        width: parent.width
        visible: pluginsVM.heldBack.length > 0
        height: visible ? held.implicitHeight + theme.metrics.spacing * 2 : 0

        Column {
            id: held
            x: theme.metrics.spacing
            y: theme.metrics.spacing
            width: parent.width - x * 2
            spacing: theme.metrics.spacingSmall

            C.Label {
                width: parent.width
                wrapMode: Text.WordWrap
                text: "Kroma did not finish starting last time, so these plugins were left out: "
                    + pluginsVM.heldBack.join(", ")
                textStyle: "small"
            }
            Row {
                spacing: theme.metrics.spacingSmall
                C.Button { text: "Try again"; onClicked: pluginsVM.restart() }
                C.Button { text: "Turn off"; flat: true; onClicked: pluginsVM.turnOffHeldBack() }
            }
        }
    }

    // ============================================================ installed
    SettingsGroup {
        label: "Installed plugins"
        info: "Plugins add what Kroma does not do on its own: searching online, fetching audio, identifying tracks, making instrumentals.\n\nMost run as a program of their own. Those that change Kroma itself run inside it, and start and stop with it."
        keywords: "extensions add-ons"
        width: parent.width

        Repeater {
            model: pane.plugins
            onItemAdded: pane.contentsChanged()
            onItemRemoved: pane.contentsChanged()
            delegate: PluginEntry {
                required property var modelData
                width: parent.width
                plugin: modelData
            }
        }

        SettingItem {
            label: "Install from file"
            keywords: "install add new kpp"
            width: parent.width
            implicitHeight: install.implicitHeight + 12
            Flow {
                id: install
                y: 6
                width: parent.width
                spacing: theme.metrics.spacing
                C.Button {
                    objectName: "installPluginButton"
                    text: "Install from file…"
                    iconName: "plus"
                    onClicked: kppDialog.open()
                }
                C.Label {
                    height: theme.metrics.controlHeight
                    verticalAlignment: Text.AlignVCenter
                    visible: pane.plugins.length === 0
                    text: "No plugins installed"
                    textStyle: "meta"
                }
            }
        }
    }

    // ===================================================== provider order
    // Only when two enabled plugins offer the same thing — which, with one
    // plugin, is never. The first is asked first; a later one is asked only
    // when every one before it had nothing.
    SettingsGroup {
        label: "Provider priority"
        info: "Where several plugins can do the same thing, they are asked in this order until one has an answer."
        keywords: "order first fallback"
        width: parent.width
        available: pluginsVM.contestedKinds.length > 0

        Repeater {
            model: pluginsVM.contestedKinds
            onItemAdded: pane.contentsChanged()
            onItemRemoved: pane.contentsChanged()
            delegate: SettingRow {
                id: kindBlock
                required property var modelData
                width: parent.width
                label: modelData.label
                controlWidth: 340

                Column {
                    width: parent.width
                    Repeater {
                        model: kindBlock.modelData.plugins
                        delegate: Item {
                            id: orderRow
                            required property var modelData
                            required property int index
                            width: parent.width
                            height: theme.metrics.controlHeight

                            function move(delta) {
                                var ids = kindBlock.modelData.plugins.map(function (p) { return p.id })
                                var to = orderRow.index + delta
                                if (to < 0 || to >= ids.length)
                                    return
                                var moved = ids.splice(orderRow.index, 1)[0]
                                ids.splice(to, 0, moved)
                                pluginsVM.setProviderOrder(kindBlock.modelData.kind, ids)
                            }

                            C.Label {
                                anchors.verticalCenter: parent.verticalCenter
                                width: parent.width - earlier.width - later.width - theme.metrics.spacingSmall
                                elide: Text.ElideRight
                                text: (orderRow.index + 1) + ".  " + orderRow.modelData.name
                                textStyle: "secondary"
                            }
                            C.IconButton {
                                id: earlier
                                anchors.right: later.left
                                anchors.verticalCenter: parent.verticalCenter
                                iconName: "chevron-left"
                                rotation: 90
                                implicitWidth: 28
                                implicitHeight: implicitWidth
                                enabled: orderRow.index > 0
                                tip: "Ask earlier"
                                onClicked: orderRow.move(-1)
                            }
                            C.IconButton {
                                id: later
                                anchors.right: parent.right
                                anchors.verticalCenter: parent.verticalCenter
                                iconName: "chevron-left"
                                rotation: -90
                                implicitWidth: 28
                                implicitHeight: implicitWidth
                                enabled: orderRow.index < kindBlock.modelData.plugins.length - 1
                                tip: "Ask later"
                                onClicked: orderRow.move(1)
                            }
                        }
                    }
                }
            }
        }
    }

    // ================================================================ jobs
    SettingsGroup {
        label: "Running tasks"
        keywords: "jobs progress"
        width: parent.width
        available: pluginsVM.jobs.length > 0

        Repeater {
            model: pluginsVM.jobs
            delegate: C.Label {
                required property var modelData
                width: parent.width
                elide: Text.ElideRight
                text: modelData.pluginName + " — " + (modelData.label || "working")
                      + (modelData.percent >= 0 ? "  " + Math.round(modelData.percent) + "%" : "")
                textStyle: "caption"
            }
        }
    }

    // ============================================================ one plugin

    // Laid out as a switch is, with the plugin's own settings under its name.
    component PluginEntry: SettingItem {
        id: entry

        property var plugin: ({})

        readonly property bool missing: plugin.source === "missing"
        readonly property bool dev: plugin.source === "dev"
        // On the page and not behind the info button: each of these is why the
        // plugin is not doing anything.
        readonly property var problems: {
            var found = []
            if (plugin.error) found.push(String(plugin.error))
            else if (plugin.disabledReason) found.push(String(plugin.disabledReason))
            else if (missing) found.push("Turned on in this library, but not installed on this computer.")
            var programs = plugin.programs || []
            for (var i = 0; i < programs.length; ++i) {
                if (!programs[i].available) found.push(programs[i].name + " was not found. See System.")
                else if (programs[i].stale) found.push(programs[i].name + " is out of date. See System.")
            }
            return found
        }

        objectName: "plugin:" + String(plugin.id || "")
        label: String(plugin.name || plugin.id || "")
        info: [String(plugin.description || ""),
               (plugin.provides || []).length > 0 ? "Adds: " + plugin.provides.join(", ") : "",
               pane.describeDeclarations(plugin.declares).join("\n"),
               [plugin.version ? "Version " + plugin.version : "", plugin.author ? "by " + plugin.author : "",
                plugin.running ? "running" : ""].filter(s => s !== "").join(" · ")]
              .filter(s => s !== "").join("\n\n")
        keywords: (plugin.provides || []).join(" ")
        implicitHeight: body.implicitHeight + 8

        C.Switch {
            id: toggle
            objectName: "pluginToggle"
            y: 4
            width: theme.metrics.switchWidth
            Accessible.name: "Enable " + entry.label
            Accessible.description: entry.info
            checked: entry.plugin.enabled === true
            enabled: !entry.missing && !pluginsVM.safeMode
            onEdited: value => pluginsVM.setEnabled(entry.plugin.id, value)
        }

        Column {
            id: body
            y: 4
            x: toggle.width + 16
            width: parent.width - x

            Item {
                width: parent.width
                height: Math.max(theme.metrics.controlHeight, words.implicitHeight)

                Image {
                    id: pluginIcon
                    anchors.verticalCenter: parent.verticalCenter
                    visible: String(entry.plugin.iconUrl || "") !== ""
                    width: visible ? 24 : 0
                    height: 24
                    sourceSize: Qt.size(48, 48)
                    source: String(entry.plugin.iconUrl || "")
                    fillMode: Image.PreserveAspectFit
                }
                SettingLabel {
                    id: words
                    setting: entry
                    anchors.left: pluginIcon.right
                    anchors.leftMargin: pluginIcon.visible ? theme.metrics.spacingSmall : 0
                    anchors.right: uninstall.left
                    anchors.rightMargin: theme.metrics.spacingSmall
                    anchors.verticalCenter: parent.verticalCenter
                    // Without a version its manifest could not be read, and there is
                    // nothing to vouch for.
                    description: entry.dev ? "Development copy"
                               : entry.plugin.version ? pane.describeTrust(entry.plugin.trust) : ""
                }
                C.IconButton {
                    id: uninstall
                    anchors.right: parent.right
                    anchors.verticalCenter: parent.verticalCenter
                    visible: !entry.missing && !entry.dev
                    width: visible ? implicitWidth : 0
                    iconName: "trash"
                    tip: "Uninstall " + entry.label
                    onClicked: {
                        uninstallConfirm.pluginId = entry.plugin.id
                        uninstallConfirm.pluginName = entry.plugin.name
                        uninstallConfirm.open()
                    }
                }
            }

            Repeater {
                model: entry.problems
                delegate: C.Label {
                    required property string modelData
                    width: body.width
                    bottomPadding: 6
                    wrapMode: Text.WordWrap
                    text: modelData
                    textStyle: "warningNote"
                }
            }

            // What the next launch does to it. Until then it is as it was.
            Flow {
                width: parent.width
                visible: String(entry.plugin.restart || "") !== ""
                bottomPadding: 6
                spacing: theme.metrics.spacing
                C.Label {
                    height: theme.metrics.controlHeight
                    verticalAlignment: Text.AlignVCenter
                    text: String(entry.plugin.restart || "")
                    textStyle: "caption"
                }
                C.Button { text: "Restart now"; onClicked: pluginsVM.restart() }
            }

            Repeater {
                model: entry.plugin.alsoChanges || []
                delegate: C.Label {
                    required property var modelData
                    width: body.width
                    bottomPadding: 6
                    wrapMode: Text.WordWrap
                    text: "Also changes " + modelData.part + ": " + modelData.plugins.join(", ")
                    textStyle: "caption"
                }
            }

            // The settings form, from the manifest's `contributes.settings`.
            Repeater {
                model: entry.plugin.enabled ? (entry.plugin.settings || []) : []
                delegate: Loader {
                    id: settingLoader
                    required property var modelData
                    readonly property string about: modelData.description || ""
                    function store(value) { pluginsVM.setSetting(entry.plugin.id, modelData.key, value) }
                    width: body.width
                    readonly property bool shown: item?.shown ?? true
                    visible: shown
                    height: shown ? implicitHeight : 0
                    sourceComponent: modelData.type === "bool" ? boolSetting
                                   : modelData.type === "enum" ? enumSetting
                                   : modelData.type === "int" ? intSetting
                                   : modelData.type === "file" || modelData.type === "folder"
                                     ? pathSetting
                                   : textSetting

                    Component {
                        id: boolSetting
                        ToggleSwitch {
                            width: settingLoader.width
                            label: settingLoader.modelData.label
                            info: settingLoader.about
                            checked: settingLoader.modelData.value === true
                            onToggled: value => settingLoader.store(value)
                        }
                    }
                    Component {
                        id: enumSetting
                        ChoiceSetting {
                            width: settingLoader.width
                            label: settingLoader.modelData.label
                            info: settingLoader.about
                            options: settingLoader.modelData.values
                            currentIndex: settingLoader.modelData.values.indexOf(settingLoader.modelData.value)
                            onSelected: index => settingLoader.store(settingLoader.modelData.values[index])
                        }
                    }
                    Component {
                        id: intSetting
                        NumberSetting {
                            width: settingLoader.width
                            label: settingLoader.modelData.label
                            info: settingLoader.about
                            value: Number(settingLoader.modelData.value)
                            minimum: settingLoader.modelData.min ?? -1000000
                            maximum: settingLoader.modelData.max ?? 1000000
                            onCommitted: value => settingLoader.store(Math.round(value))
                        }
                    }
                    Component {
                        id: textSetting
                        TextSetting {
                            width: settingLoader.width
                            label: settingLoader.modelData.label
                            info: settingLoader.about
                            text: String(settingLoader.modelData.value || "")
                            onEdited: text => settingLoader.store(text)
                        }
                    }
                    Component {
                        id: pathSetting
                        PathSetting {
                            objectName: "pluginPathSetting:" + settingLoader.modelData.key
                            width: settingLoader.width
                            label: settingLoader.modelData.label
                            info: settingLoader.about
                            path: String(settingLoader.modelData.value || "")
                            placeholder: settingLoader.modelData.type === "folder"
                                         ? "No folder selected" : "No file selected"
                            secondaryText: path !== "" ? "Clear" : ""
                            onRequested: pane.choosePath(entry.plugin.id, settingLoader.modelData)
                            onSecondaryRequested: settingLoader.store("")
                        }
                    }
                }
            }
        }
    }

    // ============================================================= dialogs

    // The shared pickers for file and folder settings — see `choosePath`.
    // Each hands back a URL, which the view model stores as a plain path.
    FileDialog {
        id: settingFileDialog
        fileMode: FileDialog.OpenFile
        onAccepted: pluginsVM.setSetting(pane.pathPluginId, pane.pathKey,
                                         selectedFile.toString())
    }

    FolderDialog {
        id: settingFolderDialog
        onAccepted: pluginsVM.setSetting(pane.pathPluginId, pane.pathKey,
                                         selectedFolder.toString())
    }

    FileDialog {
        id: kppDialog
        title: "Choose a plugin to install"
        nameFilters: ["Kroma Player plugins (*.kpp)", "All files (*)"]
        onAccepted: {
            var found = pluginsVM.inspect(selectedFile)
            if (found.error) {
                pane.notify(found.error, true)
                return
            }
            trustDialog.openFor(selectedFile, found)
        }
    }

    // What a package is and what it will change, read from the package without
    // running any of it — the last moment to say no. Only "It says it" is the
    // plugin's own word for it.
    Popup {
        id: trustDialog
        objectName: "pluginTrustDialog"

        property var url: null
        property var info: ({})

        function openFor(fileUrl, found) {
            url = fileUrl
            info = found
            open()
        }

        modal: true
        dim: true
        padding: 0
        closePolicy: Popup.CloseOnEscape
        anchors.centerIn: Overlay.overlay
        width: Math.min(500, (Overlay.overlay?.width ?? Infinity) - 32)

        background: S.Part { name: "dialog"; kind: S.Part.Popup; theme: S.ThemeScope.instance }

        // Plain, because most of the words are the package's.
        component Words: C.Label {
            width: trustDialog.width - theme.metrics.spacingLarge * 2
            visible: text !== ""
            wrapMode: Text.WordWrap
            textFormat: Text.PlainText
        }

        contentItem: Column {
            spacing: theme.metrics.spacing
            padding: theme.metrics.spacingLarge

            Words {
                text: "Install " + (trustDialog.info.name || "this plugin") + "?"
                color: theme.palette.text
                textStyle: "heading"
                font.weight: Font.DemiBold
            }

            Words {
                text: [trustDialog.info.version ? "Version " + trustDialog.info.version : "",
                       trustDialog.info.author ? "by " + trustDialog.info.author : "",
                       trustDialog.info.installedVersion
                       ? "replaces version " + trustDialog.info.installedVersion : ""]
                      .filter(function (s) { return s !== "" }).join("  ·  ")
                textStyle: "meta"
            }

            Words {
                text: trustDialog.info.description || ""
                textStyle: "caption"
            }

            Words {
                visible: !unchecked.visible
                text: pane.describeTrust(trustDialog.info.trust)
                textStyle: "bodyStrong"
            }

            S.Part {
                id: unchecked
                name: "warningNotice"
                kind: S.Part.Panel
                theme: S.ThemeScope.instance
                visible: !trustDialog.info.trust
                width: trustDialog.width - theme.metrics.spacingLarge * 2
                height: warning.implicitHeight + theme.metrics.spacing * 2

                Column {
                    id: warning
                    x: theme.metrics.spacing
                    y: theme.metrics.spacing
                    spacing: theme.metrics.spacingSmall
                    Words {
                        width: unchecked.width - warning.x * 2
                        text: pane.describeTrust("")
                        textStyle: "bodyStrong"
                    }
                    Words {
                        width: unchecked.width - warning.x * 2
                        text: "It can reach your files and your library. Only install it if "
                            + "you trust who made it."
                        textStyle: "small"
                    }
                }
            }

            Words {
                readonly property string changes:
                    pane.describeChanges(trustDialog.info.parts, "part of the interface", "parts of the interface")
                    + pane.describeChanges(trustDialog.info.functions, "function", "functions")
                    + pane.describeChanges(trustDialog.info.pages, "new page", "new pages")
                    + pane.describeChanges(trustDialog.info.hides, "hidden page", "hidden pages")
                text: [changes !== "" ? "It changes" + changes : "",
                       trustDialog.info.restart ? "Starts after a restart" : ""]
                      .filter(function (s) { return s !== "" }).join("\n")
                textStyle: "small"
                lineHeight: 1.3
            }

            Words {
                readonly property var says: pane.describeDeclarations(trustDialog.info.declares)
                text: [says.length > 0 ? "It says it\n• " + says.join("\n• ") : "",
                       (trustDialog.info.programs || []).length > 0
                       ? "Needs: " + trustDialog.info.programs.join(", ") : "",
                       trustDialog.info.hasTerms
                       ? "It has terms you will be asked to agree to before it is turned on." : ""]
                      .filter(function (s) { return s !== "" }).join("\n\n")
                textStyle: "small"
                lineHeight: 1.3
            }

            Row {
                anchors.right: parent.right
                anchors.rightMargin: theme.metrics.spacingLarge
                spacing: theme.metrics.spacingSmall

                C.Button {
                    text: "Cancel"
                    flat: true
                    onClicked: trustDialog.close()
                }
                C.Button {
                    objectName: "pluginInstallConfirm"
                    text: "Install"
                    primary: true
                    onClicked: {
                        trustDialog.close()
                        pluginsVM.install(trustDialog.url)
                    }
                }
            }
        }
    }

    ConfirmDialog {
        id: uninstallConfirm
        property string pluginId: ""
        property string pluginName: ""
        title: "Uninstall " + pluginName + "?"
        body: "Its program files are removed from this computer. Everything it "
            + "added to your library stays — the ids it found, your settings for "
            + "it and your agreement to its terms — so installing it again picks "
            + "up where it left off."
        confirmText: "Uninstall"
        danger: true
        onConfirmed: {
            if (pluginsVM.uninstall(pluginId))
                pane.notify(pluginName + " uninstalled", false)
        }
    }
}
