import QtQuick
import EqUi

// The update-type icons of a Mods or Addons row, drawn right after the name and version:
//   ★ DXVK v3.1.1 [update]                       folder · link · trash · X
// The same two actions the MPQ page keeps in its action column (primary: install / reinstall / update / manage / retry,
// and replace), made by the same icons, tips and sizes (SkinRowActions), only placed beside the name. It takes no room
// when the row offers neither (implicitWidth is zero), so a row without an update has no gap, and it does not reserve a
// slot, so a long name is cut by the caller's maxWidth, never pushed over its neighbours.
Row {
    id: root
    property string primary: ""
    property string primaryDetail: ""
    property bool replaceVisible: false
    property bool awake: true                     // the pointer is on the row: Replace only shows then
    signal primaryClicked()
    signal replace()
    spacing: 2
    leftPadding: visibleChildren.length > 0 ? 4 : 0               // a small, constant gap after the version
    visible: root.primary !== "" || root.replaceVisible

    readonly property var primaryKinds: ({ install: "icon.download", reinstall: "icon.download", update: "icon.up",
                                           manage: "icon.check", retry: "icon.refresh" })
    readonly property var primaryLines: ({ install: "download", reinstall: "download", update: "arrow-up",
                                           manage: "manage", retry: "refresh" })
    readonly property var primaryNames: ({ install: app.t("Install"), reinstall: app.t("Reinstall"),
                                           update: app.t("Update"), manage: app.t("Manage"), retry: app.t("Check again") })

    SkinIconButton {
        objectName: "actionPrimary"
        visible: root.primary !== ""
        glyphKind: root.primaryLines[root.primary] || ""
        kind: root.primaryKinds[root.primary] || "icon.download"
        tip: (root.primaryNames[root.primary] || "") + (root.primaryDetail !== "" ? "\n" + root.primaryDetail : "")
        onClicked: root.primaryClicked()
    }
    SkinIconButton {
        objectName: "actionReplace"
        visible: root.replaceVisible
        kind: "icon.refresh"
        glyphKind: "replace"
        opacity: root.awake || activeFocus ? 1 : 0
        tip: app.t("Replace")
        onClicked: root.replace()
    }
}
