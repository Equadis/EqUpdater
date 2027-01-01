import QtQuick
import QtQuick.Layouts
import QtQuick.Controls.Basic as C
import Qt.labs.qmlmodels
import EqUi

// Addons: search, one virtualised list (the only scroller), a footer with
// Update all. Rows come from the keyed Python model: one addon changing
// repaints one delegate; typing in the search box filters in Python.
SkinPanel {
    id: root
    objectName: "addonsPanel"
    Component.onCompleted: addons.open()

    SkinPageHead {
        id: head
        anchors { left: parent.left; right: parent.right; top: parent.top }
        glyph: "puzzle"
        title: app.t("Addons")
        actions: [{ name: "addCustomAddon", glyph: "plus", label: app.t("Add custom git addon"), run: function () { customSrc.open("addon") } },
                  { name: "recheckAddons", glyph: "refresh", label: app.t("Check again"), quiet: true, run: function () { addons.recheck() } }]
        fieldWidth: 180
        SkinSearchField {
            objectName: "addonSearch"
            anchors.fill: parent
            glyph: "search"
            placeholder: app.t("Search addons")
            onEdited: function (t) { addons.setFilter(t) }
        }
    }

    ListView {
        id: list
        objectName: "addonsList"
        anchors { left: parent.left; right: parent.right; top: head.bottom; bottom: foot.top
                  topMargin: 4; bottomMargin: 4 }
        clip: true
        model: addons.model
        add: SkinArrive {}
        displaced: SkinShift {}
        boundsBehavior: Flickable.StopAtBounds
        rightMargin: 12
        cacheBuffer: 400
        C.ScrollBar.vertical: SkinScrollBar {}

        reuseItems: true
        delegate: DelegateChooser {
            role: "kind"
            DelegateChoice {
                roleValue: "header"
                delegate: SkinSectionHead {
                    width: ListView.view.width - 16
                    title: model.title
                    open: model.open
                    count: model.count
                    onToggled: addons.toggleSection(model.title)
                }
            }
            DelegateChoice { roleValue: "addon"; delegate: AddonRow { } }
        }
    }

    Item {
        id: foot
        anchors { left: parent.left; right: parent.right; bottom: parent.bottom }
        height: 48
        Rectangle { anchors.left: parent.left; anchors.right: parent.right; anchors.top: parent.top; height: 1
                    color: Style.pick(Style.theme.components["divider"].colors, "normal", "#444") }
        SkinButton {
            anchors { right: parent.right; verticalCenter: parent.verticalCenter }
            visible: addons.footerMode === "update"
            kind: "button.primary"
            glyph: "download"
            text: addons.footerText
            onClicked: addons.updateAll()
        }
        SkinText {
            anchors { right: parent.right; verticalCenter: parent.verticalCenter }
            visible: addons.footerMode !== "update"
            kind: "text.dim"
            text: addons.footerText
        }
    }
}
