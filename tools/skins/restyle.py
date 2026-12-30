"""The shared look of the six official skins: pill buttons and bars, rounded windows, one bright main button, larger type.

    python tools/skins/restyle.py

The shapes and sizes are the built-in theme's (``equpdater/core/skin.py``); this gives each skin its own colours for them, and takes
out the square button and frame pictures the skins had before. Safe to run again. The other builders here call it when they are done.
"""

import json
import os
import shutil

from PIL import Image

SKINS = os.path.join(os.path.dirname(os.path.dirname(os.path.dirname(os.path.abspath(__file__)))), "skins")
SIZES = {"body": 15, "dim": 13, "heading": 17, "button": 15}
#: Shapes, sizes and pictures a skin no longer sets for itself.
SHARED = ("textures", "slice", "radius", "minHeight", "padding")
SHAPED = ("panel", "dialog", "sidebar", "button", "button.primary", "button.play", "button.small", "splitbutton.arrow", "input", "menu",
          "menu.item", "progress", "checkbox")


def flat(normal, hover, pressed, disabled):
    return {"normal": normal, "hover": hover, "pressed": pressed, "disabled": disabled, "selected": hover}


#: The Bubbles icons drawn in its old, darker gold.
GOLD_ICONS = ("add", "arrow-down", "check", "close", "download", "folder", "link", "muted", "refresh", "release", "remove", "search", "send",
              "settings", "sound", "swap", "up", "wrench")
LOOKS = {
    "bubbles": {
        "palette": {"panel": "#e60b2550", "dialog": "#ff10478c", "panelBorder": "#3f6ea8", "text": "#f6f3ea", "textDim": "#b7cae6",
                    "accent": "#ffd23f", "accentLight": "#ffe48a", "link": "#ffd23f", "danger": "#ff9d92", "ok": "#7ce69a",
                    "buttonFace": "#1f66bd", "buttonHover": "#2f82e0", "buttonPressed": "#0d2a55", "buttonDisabled": "#16386b",
                    "primary": "#ffd23f", "primaryHover": "#ffe27a", "primaryPressed": "#e3b321", "primaryText": "#1d1400", "scrim": "#a8020a1a"},
        "components": {
            "dialog": {"bottomColors": {"normal": "#ff081a35"}, "borderColors": {"normal": "#5b93d6"}},
            "card": {"colors": {"normal": "#990a2147"}, "borderColors": {"normal": "#3f6ea8"}},
            "button": {"borderColors": {"normal": "#5fa4ee", "hover": "#a9d2ff", "disabled": "#28508a"},
                       "textColors": {"normal": "#ffffff", "hover": "#ffffff", "disabled": "#8ea9cf"}},
            "nav.tab": {"textColors": {"normal": "$text", "hover": "$accentLight"}},
            "input": {"colors": flat("#ff0b2146", "#ff0b2146", "#ff0b2146", "$buttonDisabled")},
            "menu": {"colors": {"normal": "#ff0d2f63"}},
            "checkbox": {"colors": {"normal": "#ff0b2146", "selected": "$accent"}, "borderColors": {"normal": "#5b93d6"}},
            "progress": {"colors": {"normal": "#0d2a55", "selected": "$accent"}, "borderColors": {"normal": "#3f6ea8"}},
            "tooltip": {"colors": {"normal": "#ff0d2f63"}},
            "scrollbar": {"colors": {"selected": "#5b93d6", "hover": "$accent", "pressed": "$accentLight"}}},
        "background": {"bubbles": "#8fc4ee"}},
    "classic-2004": {
        "palette": {"dialog": "#fa141c28", "panelBorder": "#7a6126", "textDim": "#c4b98f", "danger": "#ff7a70",
                    "primary": "#ffd100", "primaryHover": "#ffe566", "primaryPressed": "#d9b000", "primaryText": "#221900",
                    "buttonFace": "#2c3440", "buttonHover": "#46546a"},
        "components": {
            "dialog": {"borderColors": {"normal": "#c39a35"}, "borderWidth": 2},
            "button": {"borderColors": {"normal": "#a8842c", "hover": "#ffd100", "disabled": "#4a4433"},
                       "textColors": {"normal": "#ffd100", "hover": "#ffffff", "pressed": "#e6c25a", "disabled": "#918c7a", "selected": "#ffffff"}},
            "nav.tab": {"textColors": {"normal": "#ffd100", "hover": "#ffffff"}}}},
    "battle-net": {
        "palette": {"textDim": "#a3b0c6", "panelBorder": "#2c3a56", "buttonFace": "#26334a", "buttonHover": "#34476a", "primary": "#0f84f5", "primaryHover": "#2a93ff", "primaryText": "#ffffff"},
        "components": {
            "dialog": {"borderColors": {"normal": "#3b5078"}},
            "button": {"borderColors": {"normal": "#41567f", "hover": "#4fb0ff", "disabled": "#232d3f"},
                       "textColors": {"normal": "#e9eef7", "hover": "#ffffff", "pressed": "#c9d6ea", "disabled": "#76839b", "selected": "#ffffff"}},
            "nav.tab": {"textColors": {"normal": "#b4c0d4", "hover": "#ffffff"}},
            "button.play": {"minHeight": 54, "padding": [44, 10, 44, 10]}},
        "layout": {"headerHeight": 84}},
    "turtle-wow": {
        "palette": {"panel": "#ee14160c", "dialog": "#ff1b1f10", "textDim": "#c2b994", "panelBorder": "#5a6730",
                    "primary": "#e8c14a", "primaryHover": "#f6dc8a", "primaryPressed": "#c9a333", "primaryText": "#1f1800"},
        "components": {
            "dialog": {"borderColors": {"normal": "#8a9c45"}},
            "button": {"borderColors": {"normal": "#8a9c45", "hover": "#e8c14a", "disabled": "#43462f"},
                       "textColors": {"normal": "#fff3c4", "hover": "#ffffff", "pressed": "#e8c14a", "disabled": "#9a9579", "selected": "#ffffff"}},
            "nav.tab": {"textColors": {"normal": "#e0d3a0", "hover": "#fff3c4"}}},
        "layout": {"headerHeight": 86}},
    "minimal-dark": {
        "palette": {"dialog": "#1f2228", "textDim": "#a5acb8", "panelBorder": "#3a3f49", "buttonFace": "#2f343d", "buttonHover": "#3d444f",
                    "buttonDisabled": "#262a31", "primaryText": "#ffffff"},
        "components": {"checkbox": {"borderColors": {"normal": "#6b7380"}}}},
    "minimal-light": {
        "palette": {"buttonFace": "#e3e8f0", "buttonHover": "#d2dbe9", "buttonDisabled": "#f1f3f6", "primaryText": "#ffffff", "textDim": "#525a66",
                    "panelBorder": "#c3c9d3"},
        "components": {
            "button": {"borderColors": {"normal": "#b9c2d0", "hover": "$accent", "disabled": "#dde1e7"},
                       "textColors": {"normal": "$text", "hover": "$text", "disabled": "#8a919c"}},
            "input": {"colors": flat("#f4f6f9", "#f4f6f9", "#f4f6f9", "$buttonDisabled")},
            "checkbox": {"colors": {"normal": "#ffffff", "selected": "$accent"}, "borderColors": {"normal": "#8d96a5"}},
            "scrollbar": {"colors": {"selected": "#aeb6c3"}}}},
}


def merged(base, over):
    for key, value in over.items():
        base[key] = merged(base.get(key) or {}, value) if isinstance(value, dict) else value
    return base


def recolour(path, tint):
    """The same drawing in another colour (its edges are in the transparency)."""
    im = Image.open(path).convert("RGBA")
    out = Image.new("RGBA", im.size, tuple(int(tint[i:i + 2], 16) for i in (1, 3, 5)) + (0,))
    out.putalpha(im.getchannel("A"))
    out.save(path)


def restyle(sid):
    folder = os.path.join(SKINS, sid)
    path = os.path.join(folder, "theme.json")
    with open(path, encoding="utf-8") as f:
        theme = json.load(f)
    components = theme["components"]
    for cid in SHAPED:
        for key in SHARED:
            components.get(cid, {}).pop(key, None)
    components.pop("button.play", None)
    look = LOOKS[sid]
    for cid in look.get("components", {}):                       # its colours are the ones above, not a mix with older ones
        for key in ("colors", "borderColors", "textColors"):
            components.get(cid, {}).pop(key, None)
    merged(theme, look)
    if sid == "bubbles":
        for name in GOLD_ICONS:
            recolour(os.path.join(folder, "icons", name + ".png"), look["palette"]["accent"])
    for name in list(components):
        if not components[name]:
            del components[name]
    for name, size in SIZES.items():
        theme["fonts"][name]["size"] = size
    if "metrics" in theme:
        theme["metrics"].pop("radius", None)
    for pictures in ("buttons", "panels"):
        shutil.rmtree(os.path.join(folder, pictures), ignore_errors=True)
    with open(path, "w", encoding="utf-8", newline="\n") as f:
        json.dump(theme, f, indent=2, ensure_ascii=False)
        f.write("\n")


def main(skins=tuple(LOOKS)):
    for sid in skins:
        restyle(sid)


if __name__ == "__main__":
    main()
