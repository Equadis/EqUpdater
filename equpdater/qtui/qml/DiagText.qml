import QtQuick
import QtQuick.Controls.Basic as C
import EqUi

// The text of a diagnostic view: headings, label/value lines, warnings and errors, in the skin's own
// text colours. One selectable block, so a path or a whole message can be selected and copied
// (Ctrl+C), and it scrolls by itself. `lines` is [{text, tone}]; tone "kv" lines are "label<TAB>value".
Flickable {
    id: root
    property var lines: []
    property alias textItem: edit
    clip: true
    contentWidth: width
    contentHeight: edit.contentHeight + 12
    boundsBehavior: Flickable.StopAtBounds
    C.ScrollBar.vertical: SkinScrollBar {}

    function esc(s) { return String(s).replace(/&/g, "&amp;").replace(/</g, "&lt;").replace(/>/g, "&gt;") }
    function col(kind) { return Style.pick(Style.theme.components[kind].textColors, "normal", "#ffffff") }
    function html(lines) {
        var body = Style.theme.fonts.body.size
        var out = "", pending = false
        for (var i = 0; i < lines.length; i++) {
            var t = lines[i].text, tone = lines[i].tone || ""
            if (t === "") { pending = true; continue }
            var top = pending ? 10 : 0
            pending = false
            var style = "margin:" + top + "px 0 3px 0;"
            if (tone === "head")
                out += "<p style='" + style + "'><span style='color:" + col("text.heading") + ";font-size:" + (body + 2) + "px;font-weight:bold'>" + esc(t) + "</span></p>"
            else if (tone === "kv") {
                var tab = t.indexOf("\t")
                var label = tab < 0 ? "" : t.substring(0, tab), value = tab < 0 ? t : t.substring(tab + 1)
                out += "<p style='" + style + "'><span style='color:" + col("text.dim") + "'>" + esc(label) + "&nbsp;&nbsp;</span><span style='color:" + col("text.body") + "'>" + esc(value) + "</span></p>"
            } else if (tone === "counts") {
                var parts = t.split("\t"), kinds = ["text.error", "text.link", "text.dim"], spans = []
                for (var j = 0; j < parts.length; j++)
                    spans.push("<span style='color:" + col(kinds[j % 3]) + ";font-weight:bold'>" + esc(parts[j]).replace(/ /g, "&nbsp;") + "</span>")
                out += "<p style='" + style + "'>" + spans.join(" <span style='color:" + col("text.dim") + "'>·</span> ") + "</p>"
            } else if (tone.indexOf("item-") === 0) {
                var level = tone === "item-err" ? "text.error" : tone === "item-warn" ? "text.link" : "text.body"
                out += "<p style='" + style + "'><span style='color:" + col(level) + ";font-weight:bold'>" + esc(t) + "</span></p>"
            } else if (tone === "sub" || tone === "subdim") {
                var small = tone === "subdim" ? "font-size:" + (body - 1) + "px;" : ""
                out += "<p style='margin:" + top + "px 0 3px 16px;'><span style='color:" + col(tone === "sub" ? "text.body" : "text.dim") + ";" + small + "'>" + esc(t) + "</span></p>"
            } else if (tone === "mono")
                out += "<p style='" + style + "white-space:pre-wrap'><span style='color:" + col("text.dim") + ";font-family:Consolas,monospace;font-size:" + (body - 1) + "px'>" + esc(t) + "</span></p>"
            else {
                var kind = tone === "err" ? "text.error" : tone === "ok" ? "text.ok" : tone === "warn" ? "text.link"
                         : tone === "dim" ? "text.dim" : "text.body"
                var bold = tone === "big" || tone === "err" ? "font-weight:bold;" : ""
                out += "<p style='" + style + "'><span style='color:" + col(kind) + ";" + bold + "'>" + esc(t) + "</span></p>"
            }
        }
        return out
    }

    TextEdit {
        id: edit
        objectName: "diagDetailText"
        width: root.width - 16
        readOnly: true
        selectByMouse: true
        persistentSelection: true
        wrapMode: TextEdit.WrapAtWordBoundaryOrAnywhere
        textFormat: TextEdit.RichText
        text: root.html(root.lines)
        color: root.col("text.body")
        selectionColor: Style.pick(Style.theme.components["text.link"].textColors, "normal", "#3399ff")
        font.family: Style.theme.fonts.body.family
        font.pixelSize: Style.theme.fonts.body.size
        renderType: Text.QtRendering
    }
}
