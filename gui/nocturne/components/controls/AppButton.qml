import QtQuick
import Quilt.Controls as C

C.Button {
    property string variant: "soft"
    property bool danger: false
    property bool enabledAction: true
    property int hPadding: 16
    primary: variant === "filled"
    flat: variant === "ghost"
    styleName: danger ? "dangerButton" : ""
    enabled: enabledAction
    horizontalPadding: hPadding
}
