import QtQuick
import Quilt.Style as S

// Anything on a settings page that a search can find: a setting, a section, a
// plugin. SettingRow and SettingsGroup are the two usual ones. Use this directly
// for something of another shape.
//
// Say whether it applies with `available`, not `visible`. A search has a say in
// that too, and the two are put together here.
Item {
    id: root
    readonly property S.ThemeInstance theme: S.ThemeScope.instance

    property string label: ""
    // The longer explanation, behind the info button.
    property string info: ""
    // Other words someone might search for.
    property string keywords: ""
    property bool available: true

    // SettingsPane collects the items that have this, and hands each its part
    // of a search's answer (see SettingsSearch.js), or null when there is none.
    readonly property bool searchable: true
    property var searchResult: null

    // Whether this belongs on the page now. For something wrapped around it to
    // read: `visible` is false whenever anything outside is hidden.
    readonly property bool shown: available && (searchResult ? searchResult.visible : true)
    visible: shown
    // The columns this is in hear of a new height even while they are hidden, as
    // they are when a search ends. A new `visible` they only hear of on screen.
    height: shown ? implicitHeight : 0
}
