import QtQuick
import EqUi

// A SkinText that may be saying something is loading: then a spinner stands in for the dots. Give it `words`, not `text`.
SkinText {
    id: root
    property string words: ""
    readonly property bool loading: Style.isLoading(words)
    text: loading ? Style.withoutDots(words) : words
    leftPadding: loading ? spin.size + 7 : 0
    SkinSpinner {
        id: spin
        visible: root.loading
        size: Math.round(root.font.pixelSize * 1.15)
        color: root.color
        y: Math.max(0, (Math.min(root.height, root.font.pixelSize * 1.6) - height) / 2)
    }
}
