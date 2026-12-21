import QtQuick
import Nocturne

import App
// Opens an artist, an album or a playlist beside whatever is on screen. Only
// there when the window has a dock to open it in. See BrowsePanels.
MenuRow {
    property string contentType: ""
    property int contentId: -1
    property bool eligible: true
    objectName: "openInNewPanel"
    text: "Open in new panel"
    iconName: "panel"
    visible: BrowsePanels.available && eligible && contentId > 0
        && BrowsePanels.kinds.includes(contentType)
    height: visible ? implicitHeight : 0
    onTriggered: BrowsePanels.open(contentType, contentId)
}
