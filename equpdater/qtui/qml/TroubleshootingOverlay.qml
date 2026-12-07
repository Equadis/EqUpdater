import QtQuick
import QtQuick.Dialogs
import QtQuick.Controls.Basic as C
import EqUi

// Troubleshooting: ONE window for every tool. The overview lists them (a button and what it does);
// choosing one shows it here, with Back to the overview. Which view is shown is `diag.view` (shared
// state, one container: tools never stack). Only the X or Escape closes the window.
Item {
    id: root
    objectName: "troubleshootingOverlay"
    visible: diag.isOpen
    readonly property string view: diag.view
    function open() { diag.openView("overview") }
    function close() { diag.close() }
    function showTool(id) {
        if (id === "logs") { general.openLogsFolder(); return }
        if (id === "session") general.refreshLog()
        diag.openView(id)
    }
    focus: visible
    onVisibleChanged: if (visible) forceActiveFocus()          // so Escape reaches this window
    property double viewChangedAt: 0
    onViewChanged: { viewChangedAt = Date.now(); if (visible) forceActiveFocus() }   // the button that was clicked may be hidden now
    Keys.onEscapePressed: close()
    Component.onCompleted: if (visible) forceActiveFocus()
    readonly property int buttonHeight: 32                     // every button in every view
    property bool detailsOpen: false

    // Modal: while this window is the top one, the keyboard stays in it. A window above it (a question,
    // sign-in, ...) takes over until it closes.
    readonly property bool onTop: visible && !dialog.open && !account.loginOpen && !social.addOpen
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
        { id: "scan", name: "Verify game files", icon: "shield-check", what: "Check game file integrity." },
        { id: "doctor", name: "Login Doctor", icon: "stethoscope", what: "Diagnose login issues." },
        { id: "attempt", name: "Game Diagnostics", icon: "activity", what: "Diagnose game and launch issues." },
        { id: "logs", name: "Open logs folder", icon: "folder", what: "View saved log files." },
        { id: "session", name: "Show Session Log", icon: "file-text", what: "View the current launcher log." }
    ]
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
        SkinButton { visible: false; kind: "button.small"; glyph: modelData.icon; iconSize: 14; text: app.t(modelData.name)
                     onImplicitWidthChanged: Qt.callLater(root.measureGroup) }
        onCountChanged: Qt.callLater(root.measureGroup)
    }
    Repeater {
        id: dm
        model: root.actions
        SkinText { visible: false; kind: "text.body"; text: app.t(modelData.what)
                   onImplicitWidthChanged: Qt.callLater(root.measureGroup) }
    }
    readonly property string title: view === "doctor" ? app.t("Login Doctor")
        : view === "scan" ? app.t("Verify game files")
        : view === "attempt" ? app.t("Game Diagnostics")
        : view === "session" ? app.t("Show Session Log") : app.t("Troubleshooting")

    Rectangle {
        anchors.fill: parent
        color: Style.pick(Style.theme.components["scrim"].colors, "normal", "#99000000")
    }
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
        width: Math.min(root.view === "overview" ? box.padLeft + box.padRight + root.buttonW + 16 + root.descW : 900, parent.width - 30)
        // the overview is a short list and is as tall as it needs to be; the tools keep one size between them
        height: root.view === "overview" ? Math.min(box.padTop + head.height + 10 + rows.implicitHeight + box.padBottom + 10, parent.height - 30)
                                         : Math.min(620, parent.height - 30)
        anchors.centerIn: parent

        Item {
            id: head
            anchors { left: parent.left; right: parent.right; top: parent.top }
            height: 30
            SkinBackButton { id: backArrow; objectName: "troubleBack"; visible: root.view !== "overview"
                             anchors { left: parent.left; leftMargin: box.padRight - box.padLeft; verticalCenter: parent.verticalCenter }
                             onClicked: diag.openView("overview") }
            SkinText { objectName: "troubleTitle"; kind: "panel.header"; text: root.title
                       anchors { left: parent.left; leftMargin: backArrow.visible ? 36 : 0; verticalCenter: parent.verticalCenter } }
            SkinCloseButton { anchors { right: parent.right; verticalCenter: parent.verticalCenter }
                              onClicked: root.close() }
        }

        // ── overview ───────────────────────────────────────────────────────────────
        Column {
            id: rows
            objectName: "troubleshootingRows"
            visible: root.view === "overview"
            anchors { left: parent.left; right: parent.right; top: head.bottom; topMargin: 10 }
            spacing: 6
            Repeater {
                model: root.actions
                Item {
                    width: rows.width
                    height: 34                                           // one pitch for every row
                    SkinButton {
                        objectName: "trouble_" + modelData.id
                        kind: "button.small"
                        width: root.buttonW                              // one width for the whole group: the widest button's
                        height: 32
                        anchors.verticalCenter: parent.verticalCenter
                        glyph: modelData.icon
                        iconSize: 14
                        text: app.t(modelData.name)
                        onClicked: root.showTool(modelData.id)
                    }
                    SkinText {
                        id: what
                        objectName: "troubleDesc_" + modelData.id
                        anchors { left: parent.left; leftMargin: root.buttonW + 16; right: parent.right; verticalCenter: parent.verticalCenter }
                        kind: "text.body"
                        elide: Text.ElideRight
                        text: app.t(modelData.what)
                    }
                }
            }
        }

        // ── Game Diagnostics ───────────────────────────────────────────────────────────
        Item {
            id: attemptView
            objectName: "attemptView"
            visible: root.view === "attempt"
            anchors { left: parent.left; right: parent.right; top: head.bottom; bottom: parent.bottom; topMargin: 10 }

            SkinButton {
                id: exportBtn
                objectName: "exportZip"
                width: attemptTools.groupW                           // one group with the two buttons below: all as wide as the widest
                kind: "button.primary"
                text: app.t("Export support ZIP")
                height: root.buttonHeight
                enabled: diag.hasAttempts && !diag.exporting
                onClicked: if (diag.confirmExport()) exportDialog.open()
            }
            Row {
                id: attemptTools
                readonly property real groupW: Math.max(exportBtn.implicitWidth, launchBtn.implicitWidth)
                anchors { left: parent.left; top: exportBtn.bottom; topMargin: 8 }
                spacing: 8
                SkinButton { objectName: "recheckButton"; kind: "button.small"; iconKind: "icon.refresh"; iconSize: 16
                             width: root.buttonHeight; height: root.buttonHeight
                             Accessible.name: app.t("Check again")
                             enabled: diag.hasAttempts; onClicked: diag.recheck()
                             opacity: enabled ? 1 : 0.5
                             SkinToolTipArea { tip: app.t("Check again") } }
                SkinButton { id: launchBtn; width: attemptTools.groupW; objectName: "launchDiagButton"; kind: "button.small"; text: app.t("Launch with diagnostics")
                             height: root.buttonHeight
                             enabled: diag.canLaunch; onClicked: diag.launchWithDiagnostics() }
                SkinText { anchors.verticalCenter: parent.verticalCenter; kind: "text.dim"; text: diag.statusText
                           width: attemptView.width - x - 8; elide: Text.ElideRight }
            }
            FileDialog {
                id: exportDialog
                fileMode: FileDialog.SaveFile
                nameFilters: ["ZIP (*.zip)"]
                defaultSuffix: "zip"
                currentFile: "file:///" + diag.exportDefaultName()
                onAccepted: diag.exportTo(selectedFile.toString().replace(/^file:\/\/\//, ""))
            }

            // Launch history: timestamp and a short outcome per row, one height, scrolls
            SkinText { id: histHead; kind: "text.heading"; text: app.t("Launch history")
                       anchors { left: parent.left; top: attemptTools.bottom; topMargin: 12 } }
            ListView {
                id: attempts
                objectName: "attemptsList"
                anchors { left: parent.left; top: histHead.bottom; bottom: parent.bottom; topMargin: 6 }
                width: 240
                clip: true
                model: diag.model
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
                        border.width: rowItem.current ? 1 : 0
                        border.color: Style.pick(Style.theme.components["text.link"].textColors, "normal", "#fff")
                    }
                    Column {
                        id: rowText
                        anchors { left: parent.left; leftMargin: 10; right: parent.right; rightMargin: 8; verticalCenter: parent.verticalCenter }
                        spacing: 2
                        SkinText { width: parent.width; kind: "text.body"; text: model.when; elide: Text.ElideRight
                                   font.bold: rowItem.current }
                        SkinText { width: parent.width; elide: Text.ElideRight; text: model.outcomeText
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
                objectName: "attemptDetail"
                anchors { left: split.right; leftMargin: 12; right: parent.right; top: histHead.top; bottom: parent.bottom }
                lines: root.view === "attempt" ? diag.lines : []
            }
        }

        // ── Verify game files ──────────────────────────────────────────────────────────
        Item {
            objectName: "scanView"
            visible: root.view === "scan"
            anchors { left: parent.left; right: parent.right; top: head.bottom; bottom: parent.bottom; topMargin: 10 }
            // the buttons and options share one line height, and wrap as whole controls
            Flow {
                id: scanTools
                objectName: "scanTools"
                anchors { left: parent.left; right: parent.right; top: parent.top }
                spacing: 8
                SkinButton { objectName: "scanButton"; kind: "button.primary"; text: app.t("Scan"); height: root.buttonHeight
                             enabled: !diag.scanning; onClicked: diag.startScan(root.deep, root.mpq) }
                SkinButton { objectName: "scanCancel"; kind: "button.small"; text: app.t("Cancel"); height: root.buttonHeight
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
            SkinText { id: scanStatus; anchors { left: parent.left; right: parent.right; top: scanTools.bottom; topMargin: 6 }
                       kind: "text.dim"; elide: Text.ElideRight; text: diag.statusText }
            // only the report scrolls: the controls above stay where they are
            Flickable {
                id: report
                objectName: "scanReport"
                anchors { left: parent.left; right: parent.right; top: scanStatus.bottom; bottom: parent.bottom; topMargin: 6 }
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
                        kind: "button.small"
                        height: root.buttonHeight
                        visible: diag.scanDetails.length > 0
                        text: (root.detailsOpen ? "▾  " : "▸  ") + app.t("Scan details")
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
            anchors { left: parent.left; right: parent.right; top: head.bottom; bottom: parent.bottom; topMargin: 10 }
            Row {
                id: doctorTools
                spacing: 8
                height: root.buttonHeight
                SkinButton { objectName: "repairButton"; kind: "button.primary"; text: app.t("Repair login configuration")
                             height: root.buttonHeight
                             enabled: diag.canRepair; onClicked: diag.repairLogin() }
                SkinButton { objectName: "doctorAgainButton"; kind: "button.small"; iconKind: "icon.refresh"; iconSize: 16
                             width: root.buttonHeight; height: root.buttonHeight
                             Accessible.name: app.t("Run again")
                             onClicked: diag.doctorAgain()
                             SkinToolTipArea { tip: app.t("Run again") } }
            }
            SkinText { id: doctorStatus; anchors { left: parent.left; right: parent.right; top: doctorTools.bottom; topMargin: 6 }
                       kind: "text.dim"; elide: Text.ElideRight; text: diag.statusText }
            SkinText {
                id: note
                anchors { left: parent.left; right: parent.right; bottom: parent.bottom }
                kind: "text.dim"
                wrapMode: Text.Wrap
                text: app.t("Priority Sign In") + "\n" + diag.priorityNote
            }
            DiagText {
                anchors { left: parent.left; right: parent.right; top: doctorStatus.bottom; bottom: note.top; topMargin: 6; bottomMargin: 6 }
                lines: root.view === "doctor" ? diag.lines : []
            }
        }

        // ── Session log ────────────────────────────────────────────────────────────────────
        Item {
            objectName: "sessionView"
            visible: root.view === "session"
            anchors { left: parent.left; right: parent.right; top: head.bottom; bottom: parent.bottom; topMargin: 8 }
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
