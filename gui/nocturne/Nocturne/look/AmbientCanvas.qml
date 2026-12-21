import QtQuick
import QtQuick.Effects

// The signature of this interface: the playing track's artwork, blurred to a
// wash of colour behind the whole window, cross-fading whenever the track
// changes. Kroma means colour — the app takes its colour from the music.
//
// Deliberately cheap: it samples the 128px thumbnail tier, since the result is
// blurred past recognition anyway.
//
// The wash is pushed away from the page rather than toward it — down toward
// black behind a dark interface, up toward white behind a light one — so that
// however bright the cover is, it stays behind the words on top of it. Both
// directions come from the theme; see `ambientBrightness`.
Item {
    id: root

    required property string urlString
    required property real intensity
    required property real saturation
    required property real brightness
    required property color canvas
    readonly property int fadeDuration: parent?.theme.motion.durationSlow ?? 0

    // Two layers so a track change cross-fades instead of popping.
    property string _frontUrl: ""
    property string _backUrl: ""
    property bool _frontActive: true

    onUrlStringChanged: {
        if (urlString === (_frontActive ? _frontUrl : _backUrl))
            return
        if (_frontActive) {
            _backUrl = urlString
            _frontActive = false
        } else {
            _frontUrl = urlString
            _frontActive = true
        }
    }

    Component.onCompleted: {
        _frontUrl = urlString
        _frontActive = true
    }

    Image {
        id: frontArt
        anchors.fill: parent
        source: root._frontUrl
        sourceSize.width: 128
        sourceSize.height: 128
        fillMode: Image.PreserveAspectCrop
        asynchronous: true
        cache: true
        visible: false
    }

    Image {
        id: backArt
        anchors.fill: parent
        source: root._backUrl
        sourceSize.width: 128
        sourceSize.height: 128
        fillMode: Image.PreserveAspectCrop
        asynchronous: true
        cache: true
        visible: false
    }

    MultiEffect {
        anchors.fill: parent
        source: frontArt
        autoPaddingEnabled: false
        blurEnabled: true
        blur: 1.0
        blurMax: 64
        blurMultiplier: 2.0
        saturation: root.saturation
        brightness: root.brightness
        opacity: root._frontActive && root._frontUrl !== "" ? root.intensity : 0
        Behavior on opacity { NumberAnimation { duration: root.fadeDuration } }
    }

    MultiEffect {
        anchors.fill: parent
        source: backArt
        autoPaddingEnabled: false
        blurEnabled: true
        blur: 1.0
        blurMax: 64
        blurMultiplier: 2.0
        saturation: root.saturation
        brightness: root.brightness
        opacity: !root._frontActive && root._backUrl !== "" ? root.intensity : 0
        Behavior on opacity { NumberAnimation { duration: root.fadeDuration } }
    }

    // Scrims: keep text legible no matter how bright the artwork is, and sink
    // the bottom of the window toward the player bar.
    Rectangle {
        anchors.fill: parent
        gradient: Gradient {
            GradientStop { position: 0.0; color: Qt.alpha(root.canvas, 0.58) }
            GradientStop { position: 0.55; color: Qt.alpha(root.canvas, 0.80) }
            GradientStop { position: 1.0; color: Qt.alpha(root.canvas, 0.96) }
        }
    }
}
