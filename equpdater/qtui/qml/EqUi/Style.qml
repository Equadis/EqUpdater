pragma Singleton
import QtQuick

// Pure helpers for reading a resolved component spec. No colours, paths or
// sizes live in QML: everything comes from the skin (see core/skin.py).
QtObject {
    readonly property color danger: "#a81f27"          // the same reds in every skin: they mean "removes"
    // the yellow of the name and of the unsaved mark, the same in every skin; darker where the window is light, so it stays readable
    readonly property color canary: Qt.color(pick(theme.components["window"].colors, "normal", "#000")).hslLightness > 0.6 ? "#8f7610" : "#eec626"
    readonly property color dangerHover: "#d8383f"     // under the pointer: plainly lighter, so it is clear which one is meant
    // The resolved theme, converted to a JS object ONCE per skin change.
    // Reading `skin.theme` in every component would rebuild the whole nested
    // map from Python on each access (measured: dominated start-up and skin
    // switching), so everything reads this instead.
    readonly property var theme: skin.theme

    // The skin's one bright colour: the chosen part of a switch, the tab you are on, a count.
    readonly property color accent: pick(theme.components["badge"].colors, "normal", "#fa0")

    // Motion (docs/v3/DESIGN.md): how long, in ms. All of it is 0 (at once) when the player or the system wants no movement.
    readonly property int quick: app.motion ? 120 : 0        // a fade: menus, tips, pages, anything that leaves
    readonly property int move: app.motion ? 180 : 0         // something that travels or grows: a thumb, a window
    readonly property int reveal: app.motion ? 260 : 0       // text sliding open or shut

    // A window or button is never rounder than a half circle at each end.
    // A message that ends a word with an ellipsis ("Checking…") is one that is still going on.
    function isLoading(text) { return /[^\s….](…+|\.\.\.)/.test(text || "") }
    function withoutDots(text) { return (text || "").replace(/([^\s….])(…+|\.\.\.)/g, "$1") }

    function round(radius, width, height) { return Math.min(radius, width / 2, height / 2) }

    // The drop-down that is open, if any: opening another closes it (see SkinSelect).
    property var openSelect: null
    property var selects: []          // every SkinSelect that exists, so a press on one can open it while another is open

    function pick(map, state, fallback) {
        if (!map) return fallback
        var v = map[state]
        if (v !== undefined && v !== "") return v
        v = map.normal
        return (v !== undefined && v !== "") ? v : fallback
    }
    function has(map, state) {
        return !!(map && map[state] !== undefined && map[state] !== "")
    }
    // Dark or white, whichever can be read on this colour.
    function on(c) { return 0.299 * c.r + 0.587 * c.g + 0.114 * c.b > 0.5 ? "#1a1a1a" : "#ffffff" }
    // A status colour (made for dark panels) as text: darker on a light skin, so it can be read there too.
    function ink(c, panel) { return on(panel) === "#ffffff" ? c : Qt.darker(c, 2.1) }
    // The visual state of a control, one rule for every component.
    function stateOf(enabled, pressed, selected, hovered) {
        if (!enabled) return "disabled"
        if (pressed) return "pressed"
        if (selected) return "selected"
        if (hovered) return "hover"
        return "normal"
    }
}
