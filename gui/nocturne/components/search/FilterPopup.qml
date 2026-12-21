import QtQuick
import QtQuick.Controls
import Nocturne
import App
import "../controls"
import "Filters.js" as Filters

// Building one filter: pick what to filter on, then say how.
//
// One popup with two faces rather than a menu that opens a dialog — the list of
// fields, and the editor for the one picked — so adding a filter never leaves
// the place it was asked for, and editing one opens straight onto its editor
// under the chip that was pressed.
//
// It holds no filters of its own. Everything it shows comes from `searchVM`
// (`filterValues`, `previewFilter`) and everything it does goes back through
// `addFilter` / `replaceFilter` / `removeFilter`, so the chips on the page are
// the only record of what is set. The wording is `Filters.js`'s.
Popup {
    id: root

    // -1 while adding; otherwise the position of the filter being edited.
    property int editIndex: -1
    // The field being edited, from `Filters.js`. Null shows the field list.
    property var fieldDef: null
    property string op: ""
    // The typed halves of a value: the only one, or the two ends of a range.
    property string textA: ""
    property string textB: ""
    property string unit: "days"
    // What a multi-select holds: `[{value, label}]`.
    property var picked: []
    property var choices: []
    // `searchVM.previewFilter` for the value as it stands.
    property var preview: ({ valid: false, reason: "", count: 0, unknown: 0, total: 0 })
    // Why Apply was refused, in the rare case the preview said yes first.
    property string failure: ""

    readonly property string control: fieldDef ? fieldDef.control : ""
    readonly property bool valueless: op === "unknown" || op === "known"
    readonly property bool ranged: op === "between"
    // Nothing has been entered yet, which is not the same as entering it
    // wrongly — an empty box is met with silence, not with a complaint.
    readonly property bool blank: {
        if (!fieldDef || valueless || control === "flag")
            return false
        if (control === "values")
            return picked.length === 0
        return textA.trim() === "" || (ranged && textB.trim() === "")
    }
    readonly property var units: ["days", "weeks", "months"]

    function openToAdd(anchor) {
        editIndex = -1
        fieldDef = null
        _place(anchor)
        open()
    }

    function openToEdit(anchor, index, filter) {
        var def = Filters.field(filter.field)
        if (!def)
            return
        editIndex = index
        _load(def, filter)
        _place(anchor)
        open()
    }

    function _place(anchor) {
        var at = anchor.mapToItem(root.parent, 0, anchor.height + 6)
        // Under the control that asked, left edges together — or right edges,
        // for one that sits against the right of the window.
        var fits = at.x + width <= root.parent.width - 12
        x = Math.round(fits ? at.x : at.x + anchor.width - width)
        y = Math.round(at.y)
    }

    function _list(value) {
        if (value === undefined || value === null)
            return []
        if (typeof value === "string" || value.length === undefined)
            return [value]
        return Array.prototype.slice.call(value)
    }

    function _shown(def, value) {
        return def.control === "time" ? Filters.clock(value) : String(value)
    }

    // Put a field on the editor: fresh, or with the filter being edited.
    function _load(def, filter) {
        fieldDef = def
        op = filter ? String(filter.op) : def.ops[0][0]
        var a = "", b = "", chosen = []
        unit = "days"
        failure = ""
        if (filter) {
            var value = filter.value
            if (def.control === "values") {
                var values = _list(value), names = _list(filter.names)
                for (var i = 0; i < values.length; ++i)
                    chosen.push({ value: values[i],
                                  label: String(names[i] || values[i]) })
            } else if (op === "last" && value) {
                a = String(value.n)
                unit = String(value.unit || "days")
            } else if (op === "between") {
                var ends = _list(value)
                a = _shown(def, ends[0])
                b = _shown(def, ends[1])
            } else if (def.control !== "flag" && value !== undefined && value !== null) {
                a = _shown(def, value)
            }
        } else if (op === "last") {
            // "In the last 30 days" is the one nearly everybody means, so it
            // is one press away rather than three.
            a = "30"
        }
        textA = a
        textB = b
        picked = chosen
        fieldA.text = a
        fieldB.text = b
        finder.text = ""
        _refreshChoices()
        _refreshPreview()
        Qt.callLater(root._focusEditor)
    }

    function _focusEditor() {
        if (!root.fieldDef)
            return
        if (root.control === "values") finder.forceFocus()
        else if (!root.valueless && root.control !== "flag") fieldA.forceFocus()
        else editorPane.forceActiveFocus()
    }

    function clause() {
        var def = fieldDef
        if (!def)
            return null
        if (valueless)
            return { field: def.key, op: op }
        if (def.control === "values")
            return { field: def.key, op: op,
                     value: picked.map(function (p) { return p.value }) }
        if (op === "last")
            return { field: def.key, op: op, value: { n: textA.trim(), unit: unit } }
        if (ranged)
            return { field: def.key, op: op, value: [textA.trim(), textB.trim()] }
        return { field: def.key, op: op, value: textA.trim() }
    }

    function _refreshChoices() {
        if (control !== "values") {
            choices = []
            return
        }
        var found = searchVM.filterValues(fieldDef.key, finder.text, 80)
        if (finder.text.trim() === "" && picked.length > 0) {
            // What is already ticked goes first, so editing a filter opens on
            // what it holds rather than on a list that may not reach it.
            var rest = []
            for (var i = 0; i < found.length; ++i)
                if (!_isPicked(found[i].value))
                    rest.push(found[i])
            found = picked.map(function (p) {
                return { value: p.value, label: p.label, count: "" }
            }).concat(rest)
        }
        choices = found
    }

    function _refreshPreview() {
        failure = ""
        preview = fieldDef && !blank && control !== "flag"
                ? searchVM.previewFilter(clause())
                : { valid: false, reason: "", count: 0, unknown: 0, total: 0 }
    }

    function _isPicked(value) {
        for (var i = 0; i < picked.length; ++i)
            if (picked[i].value === value)
                return true
        return false
    }

    function _toggle(choice) {
        var next = picked.filter(function (p) { return p.value !== choice.value })
        if (next.length === picked.length)
            next.push({ value: choice.value, label: choice.label })
        picked = next
    }

    function setOp(next) {
        op = next
        _refreshPreview()
        Qt.callLater(root._focusEditor)
    }

    function apply(raw) {
        var wanted = raw || clause()
        var refused = editIndex >= 0 ? searchVM.replaceFilter(editIndex, wanted)
                                     : searchVM.addFilter(wanted)
        if (refused !== "") {
            failure = refused
            return
        }
        close()
    }

    function applyIfReady() {
        if (control === "flag" || blank)
            return
        if (valueless) {
            apply()
            return
        }
        // The preview trails the typing by a beat; Enter should answer for
        // what is in the box, not for what was there a moment ago.
        previewTimer.stop()
        _refreshPreview()
        if (preview.valid)
            apply()
    }

    onPickedChanged: previewTimer.restart()
    onUnitChanged: previewTimer.restart()

    Timer { id: previewTimer; interval: 140; onTriggered: root._refreshPreview() }
    Timer { id: choiceTimer; interval: 120; onTriggered: root._refreshChoices() }

    width: 328
    padding: 8
    margins: 12
    focus: true
    closePolicy: Popup.CloseOnEscape | Popup.CloseOnPressOutside

    enter: Transition {
        NumberAnimation { property: "opacity"; from: 0; to: 1
                          duration: Appearance.reducedMotion ? 0 : Theme.fast }
    }
    exit: Transition {
        NumberAnimation { property: "opacity"; from: 1; to: 0
                          duration: Appearance.reducedMotion ? 0 : Theme.fast }
    }

    background: Rectangle {
        color: Theme.menuBg
        radius: Theme.radius
        border.width: 1
        border.color: Theme.lineHard
    }

    onOpened: {
        if (fieldDef) _focusEditor()
        else { fieldList.currentIndex = 1; fieldList.forceActiveFocus() }
    }

    contentItem: Item {
        implicitHeight: root.fieldDef ? editorPane.implicitHeight : pickerPane.implicitHeight

        // ------------------------------------------------------ the fields

        Column {
            id: pickerPane
            objectName: "filterFieldPane"
            width: parent.width
            visible: !root.fieldDef

            ListView {
                id: fieldList
                objectName: "filterFieldList"
                width: parent.width
                // Every field at once where the window has the room for it:
                // a list this short should not need scrolling to be read.
                height: Math.min(contentHeight,
                                 Math.max(200, (root.parent ? root.parent.height : 600)
                                               - root.y - 64))
                clip: true
                boundsBehavior: Flickable.StopAtBounds
                model: Filters.pickerRows("")
                highlightMoveDuration: 0
                ScrollBar.vertical: EdgeScrollBar {}

                function step(by) {
                    var i = currentIndex
                    do { i += by } while (i >= 0 && i < count && model[i].header)
                    if (i >= 0 && i < count)
                        currentIndex = i
                }
                Keys.onDownPressed: step(1)
                Keys.onUpPressed: step(-1)
                Keys.onReturnPressed: if (currentIndex >= 0) root._load(
                    Filters.field(model[currentIndex].key), null)
                Keys.onEnterPressed: if (currentIndex >= 0) root._load(
                    Filters.field(model[currentIndex].key), null)

                delegate: Item {
                    id: fieldRow
                    required property var modelData
                    required property int index
                    readonly property bool current: ListView.isCurrentItem && fieldList.activeFocus

                    width: ListView.view.width
                    height: modelData.header ? 26 : 30
                    Accessible.role: modelData.header ? Accessible.StaticText : Accessible.MenuItem
                    Accessible.name: modelData.header ? modelData.label
                                   : modelData.label + ", " + modelData.hint

                    Rectangle {
                        anchors.fill: parent
                        radius: 7
                        visible: !fieldRow.modelData.header
                        color: fieldHover.containsMouse || fieldRow.current
                               ? Theme.raised : "transparent"
                    }
                    Text {
                        x: fieldRow.modelData.header ? 9 : 11
                        // A heading sits on the floor of its band, close to
                        // the rows it names; a row centres.
                        y: fieldRow.modelData.header ? parent.height - height - 5
                                                     : Math.round((parent.height - height) / 2)
                        text: fieldRow.modelData.header ? fieldRow.modelData.label.toUpperCase()
                                                        : fieldRow.modelData.label
                        color: fieldRow.modelData.header ? Theme.faint : Theme.text
                        font.family: Theme.fontFamily
                        font.pixelSize: fieldRow.modelData.header ? Theme.fzMicro : Theme.fzBody
                        font.letterSpacing: fieldRow.modelData.header ? 0.8 : 0
                        font.weight: fieldRow.modelData.header ? Font.DemiBold : Font.Normal
                    }
                    Text {
                        visible: !fieldRow.modelData.header
                        anchors.right: parent.right
                        anchors.rightMargin: 11
                        anchors.verticalCenter: parent.verticalCenter
                        text: fieldRow.modelData.hint || ""
                        color: Theme.faint
                        font.family: Theme.fontFamily
                        font.pixelSize: Theme.fzTiny
                    }
                    MouseArea {
                        id: fieldHover
                        anchors.fill: parent
                        enabled: !fieldRow.modelData.header
                        hoverEnabled: true
                        cursorShape: Qt.PointingHandCursor
                        onClicked: root._load(Filters.field(fieldRow.modelData.key), null)
                    }
                }
            }

            Item { width: 1; height: 6 }
            Rectangle { width: parent.width; height: 1; color: Theme.lineSoft }
            Text {
                width: parent.width
                topPadding: 8
                bottomPadding: 3
                leftPadding: 9
                text: "Tip: type  bpm>120  or  year:2024  in the search box"
                color: Theme.faint
                font.family: Theme.fontFamily
                font.pixelSize: Theme.fzTiny
            }
        }

        // ------------------------------------------------------ the editor

        Column {
            id: editorPane
            objectName: "filterEditorPane"
            width: parent.width
            visible: root.fieldDef !== null
            spacing: 10

            Keys.onReturnPressed: root.applyIfReady()
            Keys.onEnterPressed: root.applyIfReady()

            Item {
                width: parent.width
                height: 30

                IconButton {
                    id: backToFields
                    visible: root.editIndex < 0
                    anchors.verticalCenter: parent.verticalCenter
                    icon: "chevronLeft"
                    iconSize: 16
                    diameter: 28
                    tooltip: "All filters"
                    Accessible.role: Accessible.Button
                    Accessible.name: "Back to all filters"
                    onClicked: {
                        root.fieldDef = null
                        fieldList.forceActiveFocus()
                    }
                }
                Text {
                    anchors.left: backToFields.visible ? backToFields.right : parent.left
                    anchors.leftMargin: backToFields.visible ? 4 : 6
                    anchors.verticalCenter: parent.verticalCenter
                    text: root.fieldDef ? root.fieldDef.label : ""
                    color: Theme.text
                    font.family: Theme.fontFamily
                    font.pixelSize: Theme.fzMed
                    font.weight: Font.DemiBold
                }
                Text {
                    visible: root.editIndex >= 0
                    anchors.right: parent.right
                    anchors.rightMargin: 6
                    anchors.verticalCenter: parent.verticalCenter
                    text: "Remove"
                    color: removeHover.containsMouse ? Theme.danger : Theme.dim
                    font.family: Theme.fontFamily
                    font.pixelSize: Theme.fzSmall
                    Accessible.role: Accessible.Button
                    Accessible.name: "Remove this filter"
                    MouseArea {
                        id: removeHover
                        anchors.fill: parent
                        anchors.margins: -6
                        hoverEnabled: true
                        cursorShape: Qt.PointingHandCursor
                        onClicked: {
                            searchVM.removeFilter(root.editIndex)
                            root.close()
                        }
                    }
                }
            }

            // How to compare. Not offered where there is only one way.
            Flow {
                width: parent.width
                spacing: 6
                visible: root.control !== "flag" && opRepeater.count > 1

                Repeater {
                    id: opRepeater
                    model: {
                        var def = root.fieldDef
                        if (!def)
                            return []
                        var ops = def.ops.slice()
                        // A filter that arrived from a typed shortcut can
                        // carry a comparison this editor does not offer; it is
                        // listed while it is the one in use.
                        var known = ops.some(function (o) { return o[0] === root.op })
                        if (!known && root.op !== "")
                            ops.push([root.op, Filters.opLabel(def.key, root.op)])
                        return ops
                    }
                    delegate: SearchChip {
                        required property var modelData
                        text: modelData[1]
                        selected: root.op === modelData[0]
                        onClicked: root.setOp(modelData[0])
                    }
                }
            }

            // A yes or a no needs no editor: either answer is the filter.
            Column {
                width: parent.width
                visible: root.control === "flag"
                spacing: 2

                Repeater {
                    model: root.control === "flag"
                           ? [{ value: true, label: "Has " + Filters.noun(root.fieldDef) },
                              { value: false, label: "No " + Filters.noun(root.fieldDef) }]
                           : []
                    delegate: Item {
                        id: flagRow
                        required property var modelData
                        width: parent.width
                        height: 34
                        Accessible.role: Accessible.Button
                        Accessible.name: modelData.label
                        Rectangle {
                            anchors.fill: parent
                            radius: 7
                            color: flagHover.containsMouse ? Theme.raised : "transparent"
                        }
                        Text {
                            anchors.left: parent.left
                            anchors.leftMargin: 11
                            anchors.verticalCenter: parent.verticalCenter
                            text: flagRow.modelData.label
                            color: Theme.text
                            font.family: Theme.fontFamily
                            font.pixelSize: Theme.fzBody
                        }
                        MouseArea {
                            id: flagHover
                            anchors.fill: parent
                            hoverEnabled: true
                            cursorShape: Qt.PointingHandCursor
                            onClicked: root.apply({ field: root.fieldDef.key, op: "eq",
                                                    value: flagRow.modelData.value })
                        }
                    }
                }
            }

            // A typed value, or the two ends of a range.
            Row {
                width: parent.width
                spacing: 8
                visible: !root.valueless && root.control !== "values" && root.control !== "flag"

                NocturneField {
                    id: fieldA
                    objectName: "filterValueField"
                    width: root.ranged ? (parent.width - dash.width - 16) / 2
                         : (root.op === "last" ? 84 : parent.width)
                    height: 36
                    clearable: false
                    accessibleLabel: root.fieldDef ? root.fieldDef.label : ""
                    placeholder: root.op === "last" ? "30"
                               : ({ number: "120", date: "2024", time: "3:30",
                                    text: "Text" })[root.control] || ""
                    onEdited: function (text) { root.textA = text; previewTimer.restart() }
                    onAccepted: root.applyIfReady()
                }
                Text {
                    id: dash
                    visible: root.ranged
                    anchors.verticalCenter: parent.verticalCenter
                    text: "to"
                    color: Theme.faint
                    font.family: Theme.fontFamily
                    font.pixelSize: Theme.fzSmall
                }
                NocturneField {
                    id: fieldB
                    visible: root.ranged
                    width: fieldA.width
                    height: 36
                    clearable: false
                    accessibleLabel: root.fieldDef ? root.fieldDef.label + ", end of range" : ""
                    placeholder: ({ number: "130", date: "2025", time: "5:00" })[root.control] || ""
                    onEdited: function (text) { root.textB = text; previewTimer.restart() }
                    onAccepted: root.applyIfReady()
                }
                Pill {
                    visible: root.op === "last"
                    anchors.verticalCenter: parent.verticalCenter
                    itemPadding: 12
                    options: root.units
                    currentIndex: Math.max(0, root.units.indexOf(root.unit))
                    onSelected: function (index) { root.unit = root.units[index] }
                }
            }

            // Values that are actually in the library, to tick.
            Column {
                width: parent.width
                spacing: 6
                visible: root.control === "values" && !root.valueless

                NocturneField {
                    id: finder
                    objectName: "filterValueFinder"
                    width: parent.width
                    height: 36
                    iconName: "search"
                    placeholder: root.fieldDef ? "Find " + Filters.article(root.fieldDef.label) : ""
                    onEdited: function (text) { choiceTimer.restart() }
                    onAccepted: root.applyIfReady()
                }

                ListView {
                    id: choiceList
                    objectName: "filterChoiceList"
                    width: parent.width
                    height: Math.min(contentHeight, 238)
                    visible: count > 0
                    clip: true
                    boundsBehavior: Flickable.StopAtBounds
                    model: root.choices
                    ScrollBar.vertical: EdgeScrollBar {}

                    delegate: Item {
                        id: choiceRow
                        required property var modelData
                        readonly property bool on: root.picked.length >= 0
                                                   && root._isPicked(modelData.value)
                        width: ListView.view.width
                        height: 34
                        Accessible.role: Accessible.CheckBox
                        Accessible.name: modelData.label
                        Accessible.checked: on

                        Rectangle {
                            anchors.fill: parent
                            radius: 7
                            color: choiceHover.containsMouse ? Theme.raised : "transparent"
                        }
                        Rectangle {
                            id: tick
                            anchors.left: parent.left
                            anchors.leftMargin: 9
                            anchors.verticalCenter: parent.verticalCenter
                            width: 16
                            height: 16
                            radius: 5
                            color: choiceRow.on ? Theme.accent : "transparent"
                            border.width: choiceRow.on ? 0 : 1.5
                            border.color: Theme.faint
                            Icon {
                                anchors.centerIn: parent
                                visible: choiceRow.on
                                name: "check"
                                size: 12
                                strokeWidth: 2.6
                                color: Theme.accentInk
                            }
                        }
                        Text {
                            anchors.left: tick.right
                            anchors.leftMargin: 10
                            anchors.right: tally.left
                            anchors.rightMargin: 8
                            anchors.verticalCenter: parent.verticalCenter
                            text: choiceRow.modelData.label || "Unknown"
                            elide: Text.ElideRight
                            color: Theme.text
                            font.family: Theme.fontFamily
                            font.pixelSize: Theme.fzBody
                        }
                        Text {
                            id: tally
                            anchors.right: parent.right
                            anchors.rightMargin: 11
                            anchors.verticalCenter: parent.verticalCenter
                            text: choiceRow.modelData.count
                            color: Theme.faint
                            font.family: Theme.fontFamily
                            font.pixelSize: Theme.fzTiny
                        }
                        MouseArea {
                            id: choiceHover
                            anchors.fill: parent
                            hoverEnabled: true
                            cursorShape: Qt.PointingHandCursor
                            onClicked: root._toggle(choiceRow.modelData)
                        }
                    }
                }

                Text {
                    width: parent.width
                    visible: choiceList.count === 0
                    topPadding: 8
                    bottomPadding: 8
                    horizontalAlignment: Text.AlignHCenter
                    wrapMode: Text.WordWrap
                    text: finder.text.trim() !== ""
                          ? "Nothing matches “" + finder.text.trim() + "”"
                          : "Nothing in your library has one yet"
                    color: Theme.faint
                    font.family: Theme.fontFamily
                    font.pixelSize: Theme.fzSmall
                }
            }

            // What this filter would do, said before it is applied — or why it
            // is not one yet.
            Text {
                objectName: "filterPreviewText"
                width: parent.width
                leftPadding: 6
                rightPadding: 6
                visible: text !== ""
                wrapMode: Text.WordWrap
                readonly property bool wrong: root.failure !== ""
                                              || (!root.blank && !root.preview.valid
                                                  && root.preview.reason !== "")
                text: {
                    if (!root.fieldDef || root.control === "flag")
                        return ""
                    if (root.failure !== "")
                        return root.failure
                    if (root.blank)
                        return root.control === "date" && root.op !== "last"
                               ? "A year, or a date like 2024-06-15"
                               : (root.control === "values" ? "" : " ")
                    if (!root.preview.valid)
                        return root.preview.reason
                    var line = Filters.tally(root.preview.count) + " of "
                             + Filters.tally(root.preview.total)
                             + (root.preview.total === 1 ? " song" : " songs")
                    if (root.preview.unknown > 0 && !root.valueless)
                        line += " · " + Filters.tally(root.preview.unknown) + " "
                              + (root.preview.unknown === 1 ? "has " : "have ")
                              + "no " + Filters.noun(root.fieldDef)
                    return line
                }
                color: wrong ? Theme.danger : Theme.faint
                font.family: Theme.fontFamily
                font.pixelSize: Theme.fzSmall
            }

            Item {
                width: parent.width
                height: 36
                visible: root.control !== "flag"

                AppButton {
                    objectName: "filterApplyButton"
                    anchors.right: parent.right
                    height: 34
                    variant: "filled"
                    text: root.editIndex >= 0 ? "Update" : "Add filter"
                    enabledAction: root.valueless || (!root.blank && root.preview.valid)
                    onClicked: root.applyIfReady()
                }
            }
        }
    }
}
