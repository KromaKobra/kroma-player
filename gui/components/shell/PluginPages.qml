import QtQuick
import QtQml.Models
import Quilt.Controls as C
import App

// The pages of plugins, each drawn in the panel that shows it, like the ones in PageCatalog.
// One is built when it is first opened, and from then on waits out of sight like the others,
// until its plugin is off.
Item {
    id: catalog
    required property var content

    // In step with pluginsVM.pages, one at a time, so that the others stay as they are.
    ListModel { id: there }
    function keep() {
        const now = pluginsVM.pages
        for (let at = there.count - 1; at >= 0; --at) {
            const one = there.get(at)
            if (!now.some(other => other.id === one.page && other.url === one.url)) there.remove(at)
        }
        const kept = Array.from({ length: there.count }, (_, at) => there.get(at).page)
        for (const one of now) if (!kept.includes(one.id)) there.append({ page: one.id, url: one.url })
    }
    Component.onCompleted: keep()
    Connections {
        target: pluginsVM
        function onPages_changed() { catalog.keep() }
    }

    Instantiator {
        model: there
        delegate: Item {
            id: place
            required property string page
            required property string url
            parent: catalog.content.host(page)
            visible: catalog.content.shows(page)
            onVisibleChanged: build()
            Component.onCompleted: build()
            function build() {
                if (!visible || built.active) return
                pluginsVM.pageOpened(page)
                built.active = true
            }
            readonly property SizeWhileVisible _size: SizeWhileVisible {
                target: place
                width: place.parent?.width ?? 0
                height: place.parent?.height ?? 0
            }
            Loader {
                id: built
                anchors.fill: parent
                focus: true
                active: false
                source: place.url
            }
            C.Label {
                objectName: "brokenPage"
                anchors.centerIn: parent
                visible: built.status === Loader.Error
                text: "This page could not be opened"
                textStyle: "tertiary"
            }
        }
    }
}
