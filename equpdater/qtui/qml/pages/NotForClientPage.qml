import QtQuick
import EqUi

// The page of something this game client cannot take (core/clients.py): the reason, and nothing to press.
SkinPanel {
    property string pageName: ""
    SkinText {
        objectName: "notForClient"
        anchors.centerIn: parent
        width: Math.min(420, parent.width - 48)
        wrapMode: Text.Wrap
        horizontalAlignment: Text.AlignHCenter
        kind: "text.dim"
        text: modelData.id === "mpq"
              ? app.t("WoW: Forever does not read MPQ patches. It keeps its game files in another format, so there are none to install.")
              : app.t("WoW: Forever cannot load mods. The mods of 1.12 are made for the 1.12 program, and there are none for Forever.")
    }
}
