import QtQuick
import Quilt.Style as S

// Keeps what the keyboard is at in sight, on a page that scrolls. Tab and the
// arrow keys can go to something that is out of it.
//
// Only for the keyboard: a click never moves the page. A control says which it was
// with Qt's `visualFocus`, and a chart with `keyed`.
Item {
    id: root
    required property Flickable flickable
    property bool active: true
    // Whether the keyboard is at something on the page.
    readonly property bool keyed: active && _item !== null && (_item.visualFocus ?? _item.keyed ?? false) && _holds(_item)

    readonly property Item _item: Window.window?.activeFocusItem ?? null

    function _holds(item) {
        let above = item
        while (above && above !== flickable.contentItem) above = above.parent
        return !!above
    }
    function reveal() {
        if (!keyed) return
        const item = _item, page = flickable.contentItem
        // A little room around it, if there is any to spare.
        const room = Math.max(0, Math.min(S.ThemeScope.instance.metrics.spacing, (flickable.height - item.height) / 2))
        const top = item.mapToItem(page, 0, 0).y - room, bottom = top + item.height + 2 * room
        const to = bottom - top > flickable.height || top < flickable.contentY ? top
            : bottom > flickable.contentY + flickable.height ? bottom - flickable.height : flickable.contentY
        flickable.contentY = Math.max(0, Math.min(to, flickable.contentHeight - flickable.height))
    }
    // Later, when what it is in has found its place.
    on_ItemChanged: if (active) Qt.callLater(reveal)
}
