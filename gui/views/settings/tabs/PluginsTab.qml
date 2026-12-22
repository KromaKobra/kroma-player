import QtQuick
import Quilt.Style as S
import Quilt.Controls as C
import QtQuick.Controls
import QtQuick.Dialogs
import "../../../components/controls"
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
    description: "Add capabilities and manage what each extension can do."

    readonly property bool hasPlugins: typeof pluginsVM !== "undefined" && pluginsVM !== null
    readonly property var plugins: hasPlugins ? pluginsVM.plugins : []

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

    onActiveChanged: if (active && hasPlugins) pluginsVM.refresh()

    Connections {
        target: pane.hasPlugins ? pluginsVM : null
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
        visible: pane.hasPlugins && pluginsVM.safeMode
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

    // ============================================================ installed
    SettingsGroup {
        title: "Installed plugins"
        keywords: "install extensions permissions consent search download"
        width: parent.width
        spacing: theme.metrics.spacing

        C.Label {
            width: parent.width
            wrapMode: Text.WordWrap
            text: "Plugins add what Kroma Player does not do on its own — online "
                + "search, fetching audio, identifying tracks, making backing "
                + "tracks. Each runs as its own program, and nothing it does "
                + "reaches your library except through Kroma Player."
            textStyle: "caption"
        }

        C.Button {
            objectName: "installPluginButton"
            text: "Install from file…"
            iconName: "plus"
            enabled: pane.hasPlugins
            onClicked: kppDialog.open()
        }

        C.Label {
            width: parent.width
            visible: pane.plugins.length === 0
            wrapMode: Text.WordWrap
            text: "No plugins installed."
            textStyle: "meta"
        }

        Repeater {
            model: pane.plugins
            delegate: PluginCard {
                required property var modelData
                width: parent.width
                plugin: modelData
            }
        }
    }

    // ===================================================== provider order
    // Only when two enabled plugins offer the same thing — which, with one
    // plugin, is never. The first is asked first; a later one is asked only
    // when every one before it had nothing.
    SettingsGroup {
        title: "Provider priority"
        keywords: "order first fallback"
        width: parent.width
        spacing: theme.metrics.spacing
        visible: pane.hasPlugins && pluginsVM.contestedKinds.length > 0
        searchAvailable: pane.hasPlugins && pluginsVM.contestedKinds.length > 0

        C.Label {
            width: parent.width
            wrapMode: Text.WordWrap
            text: "Where more than one plugin can do the same thing, the first "
                + "is asked first."
            textStyle: "caption"
        }

        Repeater {
            model: pane.hasPlugins ? pluginsVM.contestedKinds : []
            delegate: Column {
                id: kindBlock
                required property var modelData
                width: parent.width
                spacing: 4

                C.Label {
                    text: kindBlock.modelData.label
                    textStyle: "body"
                }

                Repeater {
                    model: kindBlock.modelData.plugins
                    delegate: Row {
                        id: orderRow
                        required property var modelData
                        required property int index
                        spacing: theme.metrics.spacingSmall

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
                            width: 220
                            elide: Text.ElideRight
                            text: (orderRow.index + 1) + ".  " + orderRow.modelData.name
                            textStyle: "caption"
                        }
                        C.IconButton {
                            iconName: "chevron-left"
                            rotation: 90
                            implicitWidth: 26
                            implicitHeight: implicitWidth
                            enabled: orderRow.index > 0
                            tip: "Ask earlier"
                            onClicked: orderRow.move(-1)
                        }
                        C.IconButton {
                            iconName: "chevron-left"
                            rotation: -90
                            implicitWidth: 26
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

    // ================================================================ jobs
    SettingsGroup {
        title: "Running tasks"
        keywords: "jobs cancel progress"
        width: parent.width
        spacing: 4
        visible: pane.hasPlugins && pluginsVM.jobs.length > 0
        searchAvailable: pane.hasPlugins && pluginsVM.jobs.length > 0

        Repeater {
            model: pane.hasPlugins ? pluginsVM.jobs : []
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

    Item { width: 1; height: theme.metrics.spacingLarge }

    // ============================================================ one plugin

    component PluginCard: S.Part {
        name: "card"
        kind: S.Part.Panel
        theme: S.ThemeScope.instance
        checked: highlighted
        id: card

        property var plugin: ({})
        property bool highlighted: false
        readonly property string label: String(plugin.name || plugin.id || "")
        readonly property string description: String(plugin.description || "")
        readonly property string settingsSearchText: label + " " + description + " " + (plugin.provides || []).join(" ")

        readonly property bool missing: plugin.source === "missing"
        readonly property bool dev: plugin.source === "dev"
        readonly property string problem:
            plugin.error ? String(plugin.error)
            : plugin.disabledReason ? String(plugin.disabledReason)
            : missing ? "Turned on in this library, but not installed on this computer."
            : ""

        height: body.implicitHeight + theme.metrics.spacing * 2

        objectName: "plugin:" + String(plugin.id || "")

        Column {
            id: body
            anchors.left: parent.left
            anchors.right: parent.right
            anchors.top: parent.top
            anchors.margins: theme.metrics.spacing
            spacing: theme.metrics.spacingSmall

            Item {
                width: parent.width
                height: Math.max(titleColumn.implicitHeight, toggle.implicitHeight)

                Image {
                    id: pluginIcon
                    anchors.left: parent.left
                    anchors.verticalCenter: parent.verticalCenter
                    visible: String(card.plugin.iconUrl || "") !== ""
                    width: visible ? 28 : 0
                    height: 28
                    sourceSize: Qt.size(56, 56)
                    source: String(card.plugin.iconUrl || "")
                    fillMode: Image.PreserveAspectFit
                }

                Column {
                    id: titleColumn
                    anchors.left: pluginIcon.right
                    anchors.leftMargin: pluginIcon.visible ? theme.metrics.spacingSmall : 0
                    anchors.right: toggle.left
                    anchors.rightMargin: theme.metrics.spacing
                    anchors.verticalCenter: parent.verticalCenter
                    spacing: 2

                    C.Label {
                        width: parent.width
                        elide: Text.ElideRight
                        text: String(card.plugin.name || card.plugin.id || "")
                              + (card.plugin.version ? "  " + card.plugin.version : "")
                        textStyle: "bodyStrong"
                    }
                    C.Label {
                        width: parent.width
                        elide: Text.ElideRight
                        visible: text !== ""
                        text: [card.plugin.author ? "by " + card.plugin.author : "",
                               card.dev ? "development copy" : "",
                               card.plugin.running ? "running" : ""]
                              .filter(function (s) { return s !== "" }).join("  ·  ")
                        color: theme.palette.textTertiary
                        textStyle: "fine"
                    }
                }

                ToggleSwitch {
                    id: toggle
                    objectName: "pluginToggle"
                    anchors.right: parent.right
                    anchors.verticalCenter: parent.verticalCenter
                    width: 60
                    accessibleLabel: "Enable " + card.label
                    checked: card.plugin.enabled === true
                    enabled: !card.missing && pane.hasPlugins && !pluginsVM.safeMode
                    onToggled: function (value) { pluginsVM.setEnabled(card.plugin.id, value) }
                }
            }

            C.Label {
                width: parent.width
                visible: text !== ""
                wrapMode: Text.WordWrap
                text: String(card.plugin.description || "")
                textStyle: "caption"
            }

            C.Label {
                width: parent.width
                visible: text !== ""
                wrapMode: Text.WordWrap
                text: card.problem
                color: theme.palette.warning
                textStyle: "small"
            }

            C.Label {
                width: parent.width
                visible: (card.plugin.provides || []).length > 0
                wrapMode: Text.WordWrap
                text: "Adds: " + (card.plugin.provides || []).join(", ")
                color: theme.palette.textTertiary
                textStyle: "fine"
            }

            C.Label {
                width: parent.width
                visible: (card.plugin.declares || []).length > 0
                wrapMode: Text.WordWrap
                text: pane.describeDeclarations(card.plugin.declares).join(" · ")
                color: theme.palette.textTertiary
                textStyle: "fine"
            }

            // The programs it needs, each with whether this machine has one.
            // Settings → System has the full story and the install commands.
            Flow {
                width: parent.width
                spacing: theme.metrics.spacingSmall
                visible: (card.plugin.programs || []).length > 0

                Repeater {
                    model: card.plugin.programs || []
                    delegate: C.Label {
                        required property var modelData
                        text: modelData.name + (modelData.available
                              ? (modelData.stale ? " — out of date" : " ✓")
                              : " — not found")
                        color: modelData.available && !modelData.stale ? theme.palette.textSecondary : theme.palette.warning
                        textStyle: "fine"
                    }
                }
            }

            // The settings form, from the manifest's `contributes.settings`.
            Repeater {
                model: card.plugin.enabled ? (card.plugin.settings || []) : []
                delegate: Loader {
                    id: settingLoader
                    required property var modelData
                    width: body.width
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
                            description: settingLoader.modelData.description
                            checked: settingLoader.modelData.value === true
                            onToggled: function (value) {
                                pluginsVM.setSetting(card.plugin.id, settingLoader.modelData.key, value)
                            }
                        }
                    }
                    Component {
                        id: enumSetting
                        ChoiceSetting {
                            width: settingLoader.width
                            label: settingLoader.modelData.label
                            description: settingLoader.modelData.description || ""
                            options: settingLoader.modelData.values
                            currentIndex: settingLoader.modelData.values.indexOf(settingLoader.modelData.value)
                            onSelected: function(index) {
                                pluginsVM.setSetting(card.plugin.id, settingLoader.modelData.key, settingLoader.modelData.values[index])
                            }
                        }
                    }
                    Component {
                        id: intSetting
                        NumberSetting {
                            width: settingLoader.width
                            label: settingLoader.modelData.label
                            description: settingLoader.modelData.description || ""
                            value: Number(settingLoader.modelData.value)
                            minimum: settingLoader.modelData.min !== null
                                     && settingLoader.modelData.min !== undefined
                                     ? settingLoader.modelData.min : -1000000
                            maximum: settingLoader.modelData.max !== null
                                     && settingLoader.modelData.max !== undefined
                                     ? settingLoader.modelData.max : 1000000
                            onCommitted: function (value) {
                                pluginsVM.setSetting(card.plugin.id, settingLoader.modelData.key,
                                                     Math.round(value))
                            }
                        }
                    }
                    Component {
                        id: textSetting
                        TextSetting {
                            width: settingLoader.width
                            label: settingLoader.modelData.label
                            description: settingLoader.modelData.description || ""
                            text: String(settingLoader.modelData.value || "")
                            onEdited: function (text) {
                                pluginsVM.setSetting(card.plugin.id, settingLoader.modelData.key, text)
                            }
                        }
                    }
                    Component {
                        id: pathSetting
                        PathSetting {
                            objectName: "pluginPathSetting:" + settingLoader.modelData.key
                            width: settingLoader.width
                            label: settingLoader.modelData.label
                            description: settingLoader.modelData.description || ""
                            path: String(settingLoader.modelData.value || "")
                            placeholder: settingLoader.modelData.type === "folder"
                                         ? "No folder selected" : "No file selected"
                            secondaryText: path !== "" ? "Clear" : ""
                            onRequested: pane.choosePath(card.plugin.id, settingLoader.modelData)
                            onSecondaryRequested: {
                                pluginsVM.setSetting(card.plugin.id, settingLoader.modelData.key, "")
                            }
                        }
                    }
                }
            }

            Row {
                spacing: theme.metrics.spacingSmall
                visible: !card.missing && !card.dev

                C.Button {
                    text: "Uninstall"
                    iconName: "trash"
                    flat: true
                    styleName: "dangerButton"
                    horizontalPadding: 12
                    implicitHeight: 30
                    onClicked: {
                        uninstallConfirm.pluginId = card.plugin.id
                        uninstallConfirm.pluginName = card.plugin.name
                        uninstallConfirm.open()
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
            if (found.error && !found.id) {
                pane.notify(found.error, true)
                return
            }
            trustDialog.openFor(selectedFile, found)
        }
    }

    // What a package says it is and what it will be allowed to do, read from
    // the package without running any of it — the last moment to say no.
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
        parent: Overlay.overlay
        anchors.centerIn: parent
        width: 500

        background: S.Part { name: "dialog"; kind: S.Part.Popup; theme: S.ThemeScope.instance }

        contentItem: Column {
            spacing: theme.metrics.spacing
            padding: theme.metrics.spacingLarge

            readonly property real inner: trustDialog.width - theme.metrics.spacingLarge * 2

            C.Label {
                width: parent.inner
                wrapMode: Text.WordWrap
                text: "Install " + (trustDialog.info.name || "this plugin") + "?"
                color: theme.palette.text
                textStyle: "heading"
                font.weight: Font.DemiBold
            }

            C.Label {
                width: parent.inner
                wrapMode: Text.WordWrap
                text: [trustDialog.info.version ? "Version " + trustDialog.info.version : "",
                       trustDialog.info.author ? "by " + trustDialog.info.author : "",
                       trustDialog.info.installedVersion
                       ? "replaces version " + trustDialog.info.installedVersion : ""]
                      .filter(function (s) { return s !== "" }).join("  ·  ")
                textStyle: "meta"
            }

            C.Label {
                width: parent.inner
                visible: text !== ""
                wrapMode: Text.WordWrap
                text: trustDialog.info.description || ""
                textStyle: "caption"
            }

            C.Label {
                width: parent.inner
                wrapMode: Text.WordWrap
                text: "A plugin runs with your permissions. Only install one "
                    + "from someone you trust."
                    + (pane.describeDeclarations(trustDialog.info.declares).length > 0
                       ? " It says it:\n• " + pane.describeDeclarations(trustDialog.info.declares).join("\n• ")
                       : "")
                    + ((trustDialog.info.programs || []).length > 0
                       ? "\n\nNeeds: " + trustDialog.info.programs.join(", ") : "")
                    + (trustDialog.info.hasTerms
                       ? "\n\nIt has terms you will be asked to agree to before it is turned on."
                       : "")
                textStyle: "small"
                lineHeight: 1.3
            }

            C.Label {
                width: parent.inner
                visible: text !== ""
                wrapMode: Text.WordWrap
                text: trustDialog.info.compatible === false ? (trustDialog.info.error || "") : ""
                color: theme.palette.warning
                textStyle: "small"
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
                    enabled: trustDialog.info.compatible !== false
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
