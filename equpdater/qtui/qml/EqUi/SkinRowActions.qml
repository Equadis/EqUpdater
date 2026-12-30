import QtQuick
import EqUi

// The per-item actions of the Addons, Mods and MPQ pages: one component, so the three pages cannot drift apart.
// Icons only; the tooltip names each action. Always these slots, in this order, at one size and spacing:
//   [primary] [replace]  folder · link · trash · X
//   primary  install (download arrow) · reinstall (download arrow) · update (up arrow) · manage (check) ·
//            retry = check again (circular arrow): whichever the row offers, or nothing
//   replace  the circular reset arrow: put the source's copy in place of the local one (the page confirms first)
//   folder (open the folder) · link (open the repository, an external link) · trash (uninstall: deletes the
//   installed files) · X (stop managing: the files stay, EqUpdater lets go of them)
// An action that does not apply is dimmed and inert, never removed, so the others do not move; the primary and
// replace slots keep their width even when empty, so every row lines up.
Row {
    id: root
    property bool showPrimary: true                 // false: the page draws primary and replace beside the name (SkinInlineActions)
    property string primary: ""
    property string primaryDetail: ""             // a line under the action's name in its tooltip (a version change, say)
    property bool replaceVisible: false
    property bool folderEnabled: true
    property bool linkEnabled: true
    property bool uninstallEnabled: true
    property bool releaseEnabled: true
    property string releaseTip: app.t("Stop managing. Your files are kept.")
    signal primaryClicked()
    signal replace()
    signal folder()
    signal link()
    signal uninstall()
    signal release()
    spacing: 2
    property bool awake: true                     // the pointer is on the row: until then its icons stay in the background
    component Quiet: SkinIconButton {
        opacity: root.awake || activeFocus ? 1 : 0.6
        Behavior on opacity { NumberAnimation { duration: Style.quick } }
    }

    readonly property var primaryKinds: ({ install: "icon.download", reinstall: "icon.download", update: "icon.up",
                                           manage: "icon.check", retry: "icon.refresh" })
    readonly property var primaryLines: ({ install: "download", reinstall: "download", update: "arrow-up",
                                           manage: "manage", retry: "refresh" })
    readonly property var primaryNames: ({ install: app.t("Install"), reinstall: app.t("Reinstall"),
                                           update: app.t("Update"), manage: app.t("Manage"), retry: app.t("Check again") })

    Item {
        visible: root.showPrimary
        width: 28; height: 28
        SkinIconButton {
            objectName: "actionPrimary"
            visible: root.primary !== ""
            glyphKind: root.primaryLines[root.primary] || ""
            anchors.centerIn: parent
            kind: root.primaryKinds[root.primary] || "icon.download"
            tip: (root.primaryNames[root.primary] || "") + (root.primaryDetail !== "" ? "\n" + root.primaryDetail : "")
            onClicked: root.primaryClicked()
        }
    }
    Item {
        visible: root.showPrimary
        width: 28; height: 28
        SkinIconButton {
            objectName: "actionReplace"
            visible: root.replaceVisible
            anchors.centerIn: parent
            kind: "icon.refresh"
            glyphKind: "replace"
            tip: app.t("Replace")
            onClicked: root.replace()
        }
    }
    Quiet { objectName: "actionFolder"; kind: "icon.folder"; tip: app.t("Open folder")
                     enabled: root.folderEnabled; onClicked: root.folder() }
    Quiet { objectName: "actionLink"; kind: "icon.link"; tip: app.t("Open repository")
                     enabled: root.linkEnabled; onClicked: root.link() }
    Quiet { objectName: "actionUninstall"; kind: "icon.remove"; glyphKind: "trash"; danger: true; tip: app.t("Uninstall")
                     enabled: root.uninstallEnabled; onClicked: root.uninstall() }
    Quiet { objectName: "actionRelease"; kind: "icon.close"; tip: root.releaseTip
                     enabled: root.releaseEnabled; onClicked: root.release() }
}
