import QtQuick
import QtQuick.Dialogs
import QtQuick.Controls.Basic as C
import EqUi

// Troubleshooting: ONE window for every tool. The overview lists them (a button and what it does);
// choosing one shows it here, with Back to the overview. Which view is shown is `diag.view` (shared
// state, one container: tools never stack). Only the X or Escape closes the window.
SkinOverlay {
    id: root
    objectName: "troubleshootingOverlay"
    shown: diag.isOpen
    readonly property string view: diag.view
    function open() { diag.openView("overview") }
    function close() { diag.close() }
    function showTool(id) {
        if (id === "logs") { general.openLogsFolder(); return }
        if (id === "session") general.refreshLog()
        diag.openView(id)
    }
    property double viewChangedAt: 0
    onViewChanged: { viewChangedAt = Date.now(); if (shown) forceActiveFocus() }   // the button that was clicked may be hidden now
    Keys.onEscapePressed: close()
    readonly property int buttonHeight: 40                     // every button in every view
    property bool detailsOpen: false

    // Modal: while this window is the top one, the keyboard stays in it. A window above it (a question,
    // sign-in, ...) takes over until it closes.
    readonly property bool onTop: shown && !dialog.open && !account.loginOpen && !social.addOpen
                                  && !general.languagePromptOpen
    SkinFocusTrap { scope: root; active: root.onTop }
    readonly property Item focused: Window.activeFocusItem
    onFocusedChanged: if (onTop) Qt.callLater(reclaimFocus)
    function reclaimFocus() {
        if (!onTop) return
        for (var p = Window.activeFocusItem; p; p = p.parent)
            if (p === root) return
        forceActiveFocus()
    }
    property bool deep: true
    property bool mpq: false

    // what each action does, read from its implementation: see docs/v3/QA_CHECKLIST.md
    // (a safety note belongs in the tool's own screen and its confirmation, not in this list)
    readonly property var actions: [
        { id: "scan", name: app.t("Verify game files"), icon: "shield-check", what: app.t("Check game file integrity."), needs: "diagnostics" },
        { id: "doctor", name: app.t("Login Doctor"), icon: "stethoscope", what: app.t("Diagnose login issues."), needs: "diagnostics" },
        { id: "attempt", name: app.t("Game Diagnostics"), icon: "activity", what: app.t("Diagnose game and launch issues."), needs: "diagnostics" },
        { id: "logs", name: app.t("Open logs folder"), icon: "folder", what: app.t("View saved log files."), needs: "" },
        { id: "session", name: app.t("Show Session Log"), icon: "file-text", what: app.t("View the current launcher log."), needs: "" }
    ].filter(function (a) { return a.needs === "" || gameClient.has(a.needs) })
    // The widest button of the group and the widest description, measured (hidden copies), so the window is only as big as they need.
    property real buttonW: 120
    property real descW: 200
    function measureGroup() {
        var b = 0, d = 0
        for (var i = 0; i < bm.count; i++) if (bm.itemAt(i)) b = Math.max(b, bm.itemAt(i).implicitWidth)
        for (var j = 0; j < dm.count; j++) if (dm.itemAt(j)) d = Math.max(d, dm.itemAt(j).implicitWidth)
        if (b > 0) buttonW = Math.ceil(b)
        if (d > 0) descW = Math.ceil(d)
    }
    Repeater {
        id: bm
        model: root.actions
        SkinButton { visible: false; glyph: modelData.icon; text: modelData.name
                     onImplicitWidthChanged: Qt.callLater(root.measureGroup) }
        onCountChanged: Qt.callLater(root.measureGroup)
    }
    Repeater {
        id: dm
        model: root.actions
        SkinText { visible: false; kind: "text.body"; text: modelData.what
                   onImplicitWidthChanged: Qt.callLater(root.measureGroup) }
    }
    readonly property string title: view === "doctor" ? app.t("Login Doctor")
        : view === "scan" ? app.t("Verify game files")
        : view === "attempt" ? app.t("Game Diagnostics")
        : view === "session" ? app.t("Show Session Log") : app.t("Troubleshooting")

    SkinScrim { }
    // Takes every click, hover and wheel turn that nothing in the window used, so none reaches the
    // launcher behind. A click that starts and ends outside the window closes it.
    MouseArea {
        id: shield
        objectName: "troubleShield"
        anchors.fill: parent
        hoverEnabled: true
        acceptedButtons: Qt.AllButtons
        property bool pressedOutside: false
        function outside(m) {
            var l = box.mapFromItem(shield, m.x, m.y)
            return l.x < 0 || l.y < 0 || l.x > box.width || l.y > box.height
        }
        onPressed: function (m) { pressedOutside = outside(m) }
        // (the click that changed the view may have resized the window under the pointer: that is not an outside click)
        onClicked: function (m) {
            if (m.button === Qt.LeftButton && pressedOutside && outside(m) && Date.now() - root.viewChangedAt >= 400) root.close()
        }
        onWheel: function (w) { w.accepted = true }
    }
    SkinPanel {
        id: box
        objectName: "troubleshootingBox"
        kind: "dialog"
        // as wide as the widest button, the widest description and the padding need (the tools keep one size between them)
        width: Math.min(root.view === "overview" ? box.padLeft + box.padRight + Math.max(head.implicitWidth, root.buttonW + 16 + root.descW) : 920, parent.width - 40)
        // the overview is a short list and is as tall as it needs to be; a tool grows with what it has to say, and then scrolls
        readonly property real toolHeight: root.view === "scan" ? scanTools.height + scanStatus.height + (scanBar.visible ? 26 : 0) + reportColumn.height + 24
                                         : root.view === "doctor" ? doctorTools.height + doctorStatus.height + doctorText.contentHeight + note.height + 34
                                         : root.view === "session" ? logText.contentHeight + 8
                                         : attemptTools.height + attemptStatus.height + detail.contentHeight + 30
        height: root.view === "overview" ? Math.min(box.padTop + head.height + 16 + rows.implicitHeight + box.padBottom, parent.height - 40)
                                         : Math.min(640, Math.max(400, padTop + head.height + 14 + toolHeight + padBottom), parent.height - 40)
        anchors.centerIn: parent
        scale: root.rise

        SkinWindowHead {
            id: head
            anchors { left: parent.left; right: parent.right; top: parent.top }
            glyph: root.view === "overview" ? "wrench" : (root.actions.find(function (a) { return a.id === root.view }) || { icon: "wrench" }).icon
            title: root.title
            titleName: "troubleTitle"
            back: root.view !== "overview"
            backName: "troubleBack"
            onBackRequested: diag.openView("overview")
            onCloseRequested: root.close()
        }

        // ── overview ───────────────────────────────────────────────────────────────
        Column {
            id: rows
            objectName: "troubleshootingRows"
            visible: root.view === "overview"
            anchors { left: parent.left; right: parent.right; top: head.bottom; topMargin: 16 }
            spacing: 10
            Repeater {
                model: root.actions
                Item {
                    width: rows.width
                    height: root.buttonHeight                            // one pitch for every row
                    SkinButton {
                        objectName: "trouble_" + modelData.id
                        width: root.buttonW                              // one width for the whole group: the widest button's
                        height: parent.height
                        anchors.verticalCenter: parent.verticalCenter
                        glyph: modelData.icon
                        text: modelData.name
                        onClicked: root.showTool(modelData.id)
                    }
                    SkinText {
                        id: what
                        objectName: "troubleDesc_" + modelData.id
                        anchors { left: parent.left; leftMargin: root.buttonW + 16; right: parent.right; verticalCenter: parent.verticalCenter }
                        kind: "text.body"
                        elide: Text.ElideRight
                        text: modelData.what
                    }
                }
            }
        }

        // ── Game Diagnostics ───────────────────────────────────────────────────────────
        Item {
            id: attemptView
            objectName: "attemptView"
            visible: root.view === "attempt"
            anchors { left: parent.left; right: parent.right; top: head.bottom; bottom: parent.bottom; topMargin: 14 }

            Flow {
                id: attemptTools
                anchors { left: parent.left; right: parent.right; top: parent.top }
                spacing: 10
                SkinButton { id: launchBtn; objectName: "launchDiagButton"; kind: "button.primary"; glyph: "play"
                             text: app.t("Launch with diagnostics")
                             height: root.buttonHeight
                             enabled: diag.canLaunch; onClicked: diag.launchWithDiagnostics() }
                SkinButton { objectName: "recheckButton"; glyph: "refresh"; iconOnly: true; height: root.buttonHeight
                             text: app.t("Check again")
                             enabled: diag.hasAttempts; onClicked: diag.recheck() }
                SkinButton { objectName: "exportZip"; glyph: "export"; height: root.buttonHeight
                             text: app.t("Export support ZIP")
                             enabled: diag.hasAttempts && !diag.exporting
                             onClicked: if (diag.confirmExport()) exportDialog.open() }
            }
            SkinStatus { id: attemptStatus; anchors { left: parent.left; right: parent.right; top: attemptTools.bottom; topMargin: 8 }
                         text: diag.statusText }
            FileDialog {
                id: exportDialog
                fileMode: FileDialog.SaveFile
                nameFilters: ["ZIP (*.zip)"]
                defaultSuffix: "zip"
                currentFile: "file:///" + diag.exportDefaultName()
                onAccepted: diag.exportTo(selectedFile.toString().replace(/^file:\/\/\//, ""))
            }

            // Launch history: timestamp and a short outcome per row, one height, scrolls
            SkinHeading { id: histHead; glyph: "clock"; text: app.t("Launch history"); width: attempts.width
                          anchors { left: parent.left; top: attemptStatus.visible ? attemptStatus.bottom : attemptTools.bottom; topMargin: 14 } }
            ListView {
                id: attempts
                objectName: "attemptsList"
                anchors { left: parent.left; top: histHead.bottom; bottom: parent.bottom; topMargin: 6 }
                width: 270
                clip: true
                model: diag.model
                add: SkinArrive {}
                displaced: SkinShift {}
                boundsBehavior: Flickable.StopAtBounds
                C.ScrollBar.vertical: SkinScrollBar {}
                delegate: Item {
                    id: rowItem
                    objectName: "attemptRow"
                    readonly property bool current: model.id === diag.selectedId
                    width: attempts.width - 12
                    height: Math.max(44, rowText.implicitHeight + 14)       // the same for every row: it follows the font
                    Rectangle {
                        anchors.fill: parent
                        color: Style.pick(Style.theme.components["menu.item"].colors,
                                          rowItem.current || rowMa.containsMouse ? "hover" : "normal", "transparent")
                        radius: 12
                        border.width: rowItem.current ? 1 : 0
                        border.color: Style.pick(Style.theme.components["text.link"].textColors, "normal", "#fff")
                    }
                    SkinGlyph { id: rowMark; x: 10; size: 20; anchors.verticalCenter: parent.verticalCenter; color: outcome.color
                                kind: model.tone === "err" ? "error" : model.tone === "ok" ? "check-circle" : model.tone === "warn" ? "alert" : "clock" }
                    Column {
                        id: rowText
                        anchors { left: rowMark.right; leftMargin: 10; right: parent.right; rightMargin: 8; verticalCenter: parent.verticalCenter }
                        spacing: 2
                        SkinText { width: parent.width; kind: "text.body"; text: model.when; elide: Text.ElideRight
                                   font.weight: rowItem.current ? Font.DemiBold : Font.Normal }
                        SkinText { id: outcome; width: parent.width; elide: Text.ElideRight; text: model.outcomeText
                                   kind: model.tone === "err" ? "text.error" : model.tone === "ok" ? "text.ok"
                                       : model.tone === "warn" ? "text.link" : "text.dim" }
                    }
                    MouseArea { id: rowMa; anchors.fill: parent; hoverEnabled: true; onClicked: diag.select(model.id) }
                }
            }
            Rectangle {      // divider between the list and the detail
                id: split
                anchors { left: attempts.right; leftMargin: 6; top: histHead.top; bottom: parent.bottom }
                width: 1
                color: Style.pick(Style.theme.components["divider"].colors, "normal", "#444")
            }
            DiagText {
                id: detail
                objectName: "attemptDetail"
                anchors { left: split.right; leftMargin: 12; right: parent.right; top: histHead.top; bottom: parent.bottom }
                lines: root.view === "attempt" ? diag.lines : []
            }
        }

        // ── Verify game files ──────────────────────────────────────────────────────────
        Item {
            objectName: "scanView"
            visible: root.view === "scan"
            anchors { left: parent.left; right: parent.right; top: head.bottom; bottom: parent.bottom; topMargin: 14 }
            // the buttons and options share one line height, and wrap as whole controls
            Flow {
                id: scanTools
                objectName: "scanTools"
                anchors { left: parent.left; right: parent.right; top: parent.top }
                spacing: 8
                SkinButton { objectName: "scanButton"; kind: "button.primary"; glyph: "search"; text: app.t("Scan"); height: root.buttonHeight
                             enabled: !diag.scanning; onClicked: diag.startScan(root.deep, root.mpq) }
                SkinButton { objectName: "scanCancel"; glyph: "close"; text: app.t("Cancel"); height: root.buttonHeight
                             enabled: diag.scanning; onClicked: diag.cancelScan() }
                Item {
                    width: deepBox.implicitWidth + 8; height: root.buttonHeight
                    SkinCheckBox { id: deepBox; objectName: "scanDeep"; anchors.centerIn: parent
                                   text: app.t("Check every file's contents"); checked: root.deep; onToggled: root.deep = !root.deep }
                }
                Item {
                    width: mpqBox.implicitWidth + 8; height: root.buttonHeight
                    SkinCheckBox { id: mpqBox; objectName: "scanMpq"; anchors.centerIn: parent
                                   text: app.t("Include MPQ archives"); checked: root.mpq; onToggled: root.mpq = !root.mpq }
                }
            }
            SkinStatus { id: scanStatus; anchors { left: parent.left; right: parent.right; top: scanTools.bottom; topMargin: 10 }
                         text: diag.statusText }
            SkinProgressBar { id: scanBar; visible: diag.scanning; indeterminate: diag.scanning
                              anchors { left: parent.left; right: parent.right; top: scanStatus.bottom; topMargin: 8 } }
            // only the report scrolls: the controls above stay where they are
            Flickable {
                id: report
                objectName: "scanReport"
                anchors { left: parent.left; right: parent.right; top: scanBar.visible ? scanBar.bottom : scanStatus.bottom; bottom: parent.bottom; topMargin: 10 }
                clip: true
                contentWidth: width
                contentHeight: reportColumn.height
                boundsBehavior: Flickable.StopAtBounds
                C.ScrollBar.vertical: SkinScrollBar {}
                function scrollBy(dy) { contentY = Math.max(0, Math.min(contentY + dy, contentHeight - height)) }
                Keys.onUpPressed: scrollBy(-40)
                Keys.onDownPressed: scrollBy(40)
                Keys.onPressed: function (e) {
                    if (e.key !== Qt.Key_PageUp && e.key !== Qt.Key_PageDown) return
                    scrollBy(e.key === Qt.Key_PageUp ? -height : height)
                    e.accepted = true
                }
                Column {
                    id: reportColumn
                    width: report.width - 14
                    spacing: 8
                    DiagText {
                        objectName: "scanFindings"
                        width: parent.width
                        height: contentHeight
                        interactive: false
                        lines: root.view === "scan" ? diag.lines : []
                        onLinesChanged: if (!diag.scanning) report.contentY = 0
                    }
                    SkinButton {
                        objectName: "scanDetailsToggle"
                        height: root.buttonHeight
                        visible: diag.scanDetails.length > 0
                        glyph: root.detailsOpen ? "chevron-down" : "chevron-right"
                        text: app.t("Scan details")
                        Accessible.name: app.t("Scan details")
                        onClicked: root.detailsOpen = !root.detailsOpen
                    }
                    DiagText {
                        objectName: "scanDetails"
                        visible: root.detailsOpen && diag.scanDetails.length > 0
                        width: parent.width
                        height: contentHeight
                        interactive: false
                        lines: root.view === "scan" ? diag.scanDetails : []
                    }
                }
            }
        }

        // ── Login Doctor ─────────────────────────────────────────────────────────────────
        Item {
            objectName: "doctorView"
            visible: root.view === "doctor"
            anchors { left: parent.left; right: parent.right; top: head.bottom; bottom: parent.bottom; topMargin: 14 }
            Flow {
                id: doctorTools
                anchors { left: parent.left; right: parent.right; top: parent.top }
                spacing: 10
                SkinButton { objectName: "repairButton"; kind: "button.primary"; glyph: "bolt"; text: app.t("Repair login configuration")
                             height: root.buttonHeight
                             enabled: diag.canRepair; onClicked: diag.repairLogin() }
                SkinButton { objectName: "doctorAgainButton"; glyph: "refresh"; iconOnly: true; height: root.buttonHeight
                             text: app.t("Run again")
                             onClicked: diag.doctorAgain() }
            }
            SkinStatus { id: doctorStatus; anchors { left: parent.left; right: parent.right; top: doctorTools.bottom; topMargin: 10 }
                         text: diag.statusText }
            SkinText {
                id: note
                anchors { left: parent.left; right: parent.right; bottom: parent.bottom }
                kind: "text.dim"
                wrapMode: Text.Wrap
                text: app.t("Priority Sign In") + "\n" + diag.priorityNote
            }
            DiagText {
                id: doctorText
                anchors { left: parent.left; right: parent.right; top: doctorStatus.bottom; bottom: note.top; topMargin: 10; bottomMargin: 6 }
                lines: root.view === "doctor" ? diag.lines : []
            }
        }

        // ── Session log ────────────────────────────────────────────────────────────────────
        Item {
            objectName: "sessionView"
            visible: root.view === "session"
            anchors { left: parent.left; right: parent.right; top: head.bottom; bottom: parent.bottom; topMargin: 14 }
            Flickable {
                id: logFlick
                anchors.fill: parent
                clip: true
                contentWidth: width
                contentHeight: logText.contentHeight + 8
                boundsBehavior: Flickable.StopAtBounds
                C.ScrollBar.vertical: SkinScrollBar {}
                TextEdit {
                    id: logText
                    objectName: "sessionLogText"
                    width: logFlick.width - 14
                    readOnly: true
                    selectByMouse: true
                    wrapMode: TextEdit.Wrap
                    text: general.sessionLog
                    color: Style.pick(Style.theme.components["text.dim"].textColors, "normal", "#aaa")
                    font.family: "Consolas"
                    font.pixelSize: Style.theme.fonts.dim.size
                }
            }
        }
    }
}
