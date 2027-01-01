import QtQuick
import EqUi

// One line that says how something stands: an icon and the words, both in the colour of `tone`
// (ok: done or fine, err: it failed, warn: look at this, dim: for your information).
Item {
    id: root
    property string text: ""
    property string tone: "dim"
    property bool strong: false                      // larger, for the one line a window is about
    readonly property string kind: tone === "err" ? "text.error" : tone === "ok" ? "text.ok" : tone === "warn" ? "text.link"
                                 : tone === "body" ? "text.body" : "text.dim"
    readonly property var glyphs: ({ ok: "check-circle", err: "error", warn: "alert", dim: "info", body: "info" })
    visible: text !== ""
    readonly property bool loading: Style.isLoading(text)
    readonly property string shown: loading ? Style.withoutDots(text) : text
    SkinAppear { watch: root.text }
    implicitWidth: label.x + probe.implicitWidth
    implicitHeight: text === "" ? 0 : Math.max(label.implicitHeight, mark.height)
    SkinText { id: probe; visible: false; kind: root.kind; text: root.shown; font.weight: label.font.weight; font.pixelSize: label.font.pixelSize }
    SkinGlyph { id: mark; visible: !root.loading; kind: root.glyphs[root.tone] || "info"; size: Math.round(label.font.pixelSize * 1.35); color: label.color
                y: Math.max(0, (Math.min(label.implicitHeight, label.font.pixelSize * 1.6) - height) / 2) }
    SkinSpinner { visible: root.loading; size: mark.size; color: label.color; x: mark.x; y: mark.y }
    SkinText { id: label; x: mark.width + 8; width: Math.max(0, root.width - x); wrapMode: Text.Wrap
               kind: root.kind; text: root.shown; font.weight: root.strong ? Font.DemiBold : Font.Normal
               font.pixelSize: Style.theme.fonts.body.size + (root.strong ? 1 : 0)
               anchors.verticalCenter: parent.verticalCenter }
}
