pragma Singleton

import QtQuick

QtObject {
    // `a`/`b` are the pair a dark interface runs on; `la`/`lb` are the same two
    // hues taken deeper, because the bright originals are chosen to glow
    // against near-black and turn illegible the moment the page behind them is
    // white. Both pairs are used the same way — fill, hairline, and label — so
    // each has to carry text contrast on its own background, not just look like
    // the right colour.
    readonly property var presets: ({
        "aurora":  { label: "Aurora",  a: "#7C6CFF", b: "#22D3EE", la: "#5A45E0", lb: "#0E8FA8" },
        "ember":   { label: "Ember",   a: "#FF7A45", b: "#FFC061", la: "#D2451A", lb: "#A8680C" },
        "bloom":   { label: "Bloom",   a: "#FF5C8A", b: "#C86DD7", la: "#D62C63", lb: "#8E3FB0" },
        "verdant": { label: "Verdant", a: "#34D399", b: "#A3E635", la: "#0F8A5F", lb: "#4F7A12" },
        "ice":     { label: "Ice",     a: "#60A5FA", b: "#A78BFA", la: "#2563EB", lb: "#6D45D9" },
        "gold":    { label: "Gold",    a: "#E0B252", b: "#F5DCA4", la: "#96690F", lb: "#8A6B2E" }
    })

    readonly property var keys: ["aurora", "ember", "bloom", "verdant", "ice", "gold"]
}
