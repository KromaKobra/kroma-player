import QtQuick
import Quilt.Style as S

// The large faint glyph over an empty page or panel. Its colour is the theme's
// `emptyGlyph` ink; a theme without one gets the tertiary text colour.
S.Icon {
    id: root
    theme: S.ThemeScope.instance
    size: 34
    color: ink.named ? ink.ink : theme.palette.textTertiary

    S.Part {
        id: ink
        name: "emptyGlyph"
        kind: S.Part.Item
        theme: root.theme
        showFace: false
        visible: false
    }
}
