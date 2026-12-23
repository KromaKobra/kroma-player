pragma Singleton

import QtQuick

QtObject {
    // `a`/`b` are the pair a dark interface runs on. A light one has the same two
    // hues twice: `la`/`lb` are bright, for fills with dark ink on them, and
    // `ia`/`ib` are deep, for the words and icons that would be too faint on a white
    // page in those. `extract_palette()` gives a cover's the same brightness.
    readonly property var presets: ({
        "aurora":  { label: "Aurora",  a: "#7C6CFF", b: "#22D3EE", la: "#A094FF", lb: "#11BED9", ia: "#5A45E0", ib: "#0B7184" },
        "ember":   { label: "Ember",   a: "#FF7A45", b: "#FFC061", la: "#FF7B47", lb: "#F99600", ia: "#B83C17", ib: "#925A0A" },
        "bloom":   { label: "Bloom",   a: "#FF5C8A", b: "#C86DD7", la: "#FF749B", lb: "#D896E2", ia: "#C22658", ib: "#8E3FB0" },
        "verdant": { label: "Verdant", a: "#34D399", b: "#A3E635", la: "#28B783", lb: "#80BF18", ia: "#0D7551", ib: "#4A7211" },
        "ice":     { label: "Ice",     a: "#60A5FA", b: "#A78BFA", la: "#5FA4FA", lb: "#B7A0FB", ia: "#195AEA", ib: "#6D45D9" },
        "gold":    { label: "Gold",    a: "#E0B252", b: "#F5DCA4", la: "#CF9825", lb: "#E0A319", ia: "#885F0E", ib: "#7F622A" }
    })

    readonly property var keys: ["aurora", "ember", "bloom", "verdant", "ice", "gold"]
}
