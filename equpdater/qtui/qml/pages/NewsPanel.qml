import QtQuick
import QtQuick.Controls.Basic as C
import EqUi

// One news column (Announcements or Changelog).
//
// Scrolling: this Flickable is the ONLY scrolling item in the panel. Posts are
// plain items (no nested Flickables or scrolling text widgets), and a post's
// text is one TextEdit whose contentHeight is the only height authority.
// Every post has its item, so the height of the whole column is known and not
// guessed: a list that builds only what is on screen made the scrollbar's thumb
// grow, shrink and jump, with posts of very different heights.
SkinPanel {
    id: root
    objectName: "newsPanel"
    property var section            // NewsSectionBridge (Python)
    readonly property int previewLines: 14

    // header ---------------------------------------------------------
    SkinPageHead {
        id: head
        anchors { left: parent.left; right: parent.right; top: parent.top }
        glyph: root.section.id === "changelog" ? "file-text" : "megaphone"
        title: app.t(root.section.title)
        actions: [{ glyph: "refresh", label: app.t("Refresh"), quiet: true, busy: root.section.loading && root.visible, run: function () { root.section.refresh() } }]
    }

    SkinText {
        id: banner
        anchors { left: parent.left; right: parent.right; top: head.bottom; topMargin: 8 }
        visible: text !== ""
        kind: root.section.error !== "" ? "text.error" : "text.dim"
        wrapMode: Text.Wrap
        text: root.section.error !== ""
              ? (list.count > 0
                 ? app.t("{section} unavailable: {reason}").replace("{section}", app.t(root.section.title)).replace("{reason}", app.t(root.section.error)) + " · " + app.t("showing cached content")
                 : app.t("{section} unavailable: {reason}").replace("{section}", app.t(root.section.title)).replace("{reason}", app.t(root.section.error)))
              : root.section.note
    }

    Flickable {
        id: list
        objectName: root.section.id + "List"
        anchors {
            left: parent.left; right: parent.right; bottom: parent.bottom
            top: banner.visible ? banner.bottom : head.bottom
            topMargin: 4
        }
        clip: true
        readonly property alias count: posts.count
        contentWidth: width
        contentHeight: column.height
        boundsBehavior: Flickable.StopAtBounds
        C.ScrollBar.vertical: SkinScrollBar {}
        NumberAnimation { id: backUp; target: list; property: "contentY"; duration: Style.reveal; easing.type: Easing.OutCubic }

        Column {
          id: column
          width: list.width
          add: SkinArrive {}
          Repeater {
            id: posts
            model: root.section.model
            delegate: Item {
            id: d
            objectName: "post-" + model.id
            width: list.width - 14
            height: col.implicitHeight + 1
            // A post above the view that grows or shrinks (text arriving in the background) must not move what the
            // reader is looking at. tests/test_v3_qt.py holds that to account.
            property real was: -1
            Component.onCompleted: was = height
            onHeightChanged: {
                if (was < 0) return
                var grew = height - was
                was = height
                if (y + height - grew <= list.contentY) list.contentY += grew
            }

            Column {
                id: col
                width: parent.width
                spacing: 0

                // title row (click to expand/collapse)
                Item {
                    width: parent.width
                    implicitHeight: titleCol.implicitHeight + 22
                    height: implicitHeight
                    Column {
                        id: titleCol
                        x: 4; y: 11
                        width: parent.width - 34
                        spacing: 4
                        // The link and the NEW mark follow the last word of the title. The title keeps room for the link on every
                        // line, so opening a post never re-wraps it or pushes the link to a line of its own.
                        Item {
                            id: titleRow
                            readonly property real linkRoom: model.url !== "" ? open.implicitWidth + 8 : 0
                            readonly property real linkAt: heading.lastEnd + 8
                            readonly property real markAt: linkAt + (slot.shown > 0 ? slot.width + 8 * slot.shown : 0)
                            // decided with the link fully out, so the mark does not change lines while it slides
                            readonly property bool markBelow: model.isNew && heading.lastEnd + 8 + (model.expanded ? linkRoom : 0) + mark.width > width
                            width: parent.width
                            height: markBelow ? heading.height + 4 + mark.height : Math.max(heading.height, heading.lastY + 20)
                            SkinText {
                                id: heading
                                objectName: "postTitle"
                                property real lastEnd: 0            // where the last line ends, and where it starts
                                property real lastY: 0
                                kind: "text.heading"
                                text: model.title
                                width: titleRow.width - titleRow.linkRoom
                                wrapMode: Text.Wrap
                                color: tp.hovered ? Qt.lighter(Style.accent, 1.15) : Style.accent
                                onLineLaidOut: function (line) { lastEnd = line.implicitWidth; lastY = line.y }
                            }
                            // opening the post slides the button out from the title's right edge; closing slides it back
                            Item {
                                id: slot
                                property real shown: model.expanded && model.url !== "" ? 1 : 0
                                Behavior on shown { NumberAnimation { duration: Style.reveal; easing.type: Easing.OutCubic } }
                                visible: shown > 0
                                x: titleRow.linkAt
                                y: heading.lastY
                                width: open.width * shown
                                height: 20
                                clip: true
                                SkinIconButton {
                                    id: open
                                    objectName: "openPost"
                                    x: slot.width - width
                                    opacity: slot.shown
                                    enabled: model.expanded
                                    glyphKind: "external"
                                    size: 16
                                    height: 20
                                    ownTap: true
                                    tip: app.t("Open in Browser")
                                    onClicked: root.section.openUrl(model.url)
                                }
                            }
                            Rectangle {
                                id: mark
                                visible: model.isNew
                                x: titleRow.markBelow ? 0 : titleRow.markAt
                                y: titleRow.markBelow ? heading.height + 4 : heading.lastY
                                width: newText.implicitWidth + 14; height: 19; radius: height / 2
                                color: "#e5484d"                    // a mark, not a button: the bright red
                                SkinText { id: newText; anchors.centerIn: parent; text: app.t("NEW!"); font.weight: Font.DemiBold; font.pixelSize: 11; color: "#ffffff" }
                            }
                        }
                        SkinText {
                            kind: "text.dim"
                            width: parent.width
                            wrapMode: Text.Wrap
                            text: (model.author !== "" ? app.t("by") + " " + model.author + " · " : "")
                                  + model.dateText
                        }
                    }
                    SkinGlyph { kind: "chevron-right"; size: 16; anchors { right: parent.right; rightMargin: 6; verticalCenter: parent.verticalCenter }
                                color: Style.pick(Style.theme.components[tp.hovered ? "text.link" : "text.dim"].textColors, "normal", "#aaa")
                                rotation: model.expanded ? 90 : 0
                                Behavior on rotation { NumberAnimation { duration: Style.move; easing.type: Easing.OutCubic } } }
                    HoverHandler { id: tp; cursorShape: Qt.PointingHandCursor }
                    TapHandler { onTapped: root.section.toggle(model.id) }
                    Accessible.role: Accessible.Button
                    Accessible.name: model.title
                    activeFocusOnTab: true
                    Keys.onSpacePressed: root.section.toggle(model.id)
                    Keys.onReturnPressed: root.section.toggle(model.id)
                }

                // body: created only while the post is open, so a collapsed post
                // costs no text layout (and a long post none until it is read)
                // opening, the text slides down out from under the title; closing, it slides back and is then let go
                Item {
                    objectName: "postReveal"
                    x: 4
                    width: parent.width - 8
                    property real shown: model.expanded ? 1 : 0
                    Behavior on shown { NumberAnimation { duration: Style.reveal; easing.type: Easing.OutCubic } }
                    // only a screenful is animated: sliding a whole long post would put all of it on screen in the first frame
                    readonly property real span: Math.min(bodyLoader.height, list.height)
                    height: shown < 1 ? span * shown : bodyLoader.height
                    clip: shown < 1
                    visible: shown > 0
                    Loader {
                        id: bodyLoader
                        width: parent.width
                        active: model.expanded || parent.shown > 0
                        sourceComponent: bodyComp
                        height: item ? item.implicitHeight : 0
                        y: parent.shown < 1 ? parent.height - parent.span : 0
                        opacity: parent.shown
                    }
                }
                Component {
                    id: bodyComp
                    Item {
                        id: bodyBox
                        width: bodyLoader.width
                        implicitHeight: bodyCol.implicitHeight
                        readonly property real lineH: fm.lineSpacing
                        readonly property real limit: lineH * root.previewLines
                        readonly property bool canClamp: model.clamp && edit.contentHeight > limit + lineH
                        readonly property bool clamped: canClamp && !model.full
                        FontMetrics { id: fm; font: edit.font }
                        Column {
                            id: bodyCol
                            width: parent.width
                            spacing: 6
                            bottomPadding: 12
                            Item {
                                id: textBox
                                width: parent.width
                                property real whole: model.full ? 1 : 0                      // Read more / Show less
                                Behavior on whole { NumberAnimation { duration: Style.reveal; easing.type: Easing.OutCubic } }
                                // as above, what moves is at most a screenful; the rest is below the view either way
                                readonly property real extra: edit.contentHeight - bodyBox.limit
                                readonly property real span: Math.min(extra, list.height)
                                height: !bodyBox.canClamp ? Math.max(edit.contentHeight, 18)
                                        : whole < 1 ? bodyBox.limit + span * whole : edit.contentHeight
                                clip: bodyBox.canClamp && whole < 1
                                TextEdit {
                                    id: edit
                                    width: parent.width
                                    readOnly: true
                                    selectByMouse: true
                                    wrapMode: TextEdit.Wrap
                                    textFormat: TextEdit.RichText
                                    text: model.bodyHtml
                                    visible: model.hasBody
                                    color: Style.pick(Style.theme.components["text.body"].textColors, "normal", "#fff")
                                    selectionColor: Style.pick(Style.theme.components["text.link"].textColors, "normal", "#58f")
                                    font.family: Style.theme.components["text.body"].font.family
                                    font.pixelSize: Style.theme.components["text.body"].font.size
                                    onLinkActivated: function (link) { root.section.openUrl(link) }
                                    HoverHandler {
                                        cursorShape: edit.hoveredLink !== "" ? Qt.PointingHandCursor : Qt.IBeamCursor
                                    }
                                }
                                SkinBusyText {
                                    visible: !model.hasBody && model.error === ""
                                    kind: "text.dim"
                                    words: app.t("Loading…")
                                }
                                SkinText {
                                    visible: model.error !== ""
                                    kind: "text.error"
                                    width: parent.width
                                    wrapMode: Text.Wrap
                                    text: model.error
                                }
                            }
                            SkinButton {
                                visible: bodyBox.canClamp
                                kind: "button.link"
                                glyph: model.full ? "arrow-up" : "chevron-down"
                                text: model.full ? app.t("Show less") : app.t("Read more")
                                onClicked: {
                                    var closing = model.full, top = d.y, gone = textBox.extra - textBox.span
                                    root.section.toggleFull(model.id)
                                    // "Show less" at the end of a long post: go back up to its title while the text folds away
                                    if (closing && list.contentY > top) {
                                        list.contentY = Math.max(top, list.contentY - gone)
                                        backUp.to = top
                                        backUp.restart()
                                    }
                                }
                            }
                        }
                    }
                }

                SkinDivider { x: 4; width: parent.width - 4; opacity: 0.55 }
            }
        }

        }

        Item {
            width: list.width
            height: visible ? 60 : 0
            visible: root.section.hasMore || root.section.loading
            SkinButton {
                anchors.centerIn: parent
                visible: !root.section.loading
                glyph: "chevron-down"
                text: app.t("Show more")
                onClicked: root.section.loadMore()
            }
            SkinBusyText {
                anchors.centerIn: parent
                visible: root.section.loading
                kind: "text.dim"
                words: root.section.id === "changelog" ? app.t("Loading changelog…") : app.t("Loading announcements…")
            }
        }
        }
    }

    SkinBusyText {
        anchors.centerIn: list
        visible: list.count === 0
        SkinAppear {}
        kind: root.section.error !== "" ? "text.error" : "text.dim"
        words: root.section.loading ? (root.section.id === "changelog" ? app.t("Loading changelog…") : app.t("Loading announcements…"))
                                   : ""
    }
}
