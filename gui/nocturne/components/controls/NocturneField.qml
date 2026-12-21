import QtQuick
import Quilt.Controls as C

C.TextField {
    property alias placeholder: field.placeholderText
    id: field
    live: true
}
