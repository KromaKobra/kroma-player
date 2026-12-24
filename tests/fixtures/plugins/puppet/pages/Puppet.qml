import QtQuick

Item {
    objectName: "testPuppet"
    readonly property QtObject part: pluginsVM.part("test.puppet")
    readonly property int beats: part?.beats ?? -1
}
