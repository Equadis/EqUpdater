"""Add the paper plane (send a message) and plus (add a friend) icons to the official skins, drawn in each skin's own
icon colour and registered as icon.send and icon.add. Nothing else is rebuilt."""
import json
import os
from collections import Counter

from PIL import Image, ImageDraw

SKINS = os.path.join(os.path.dirname(os.path.abspath(__file__)), "..", "..", "skins")


def send(colour):
    big = Image.new("RGBA", (256, 256), (0, 0, 0, 0))
    d = ImageDraw.Draw(big)
    nose, left, fold, tail = (240, 20), (16, 108), (100, 148), (160, 236)
    for a, b in ((nose, left), (left, fold), (fold, nose), (nose, tail), (tail, fold)):
        d.line((a, b), fill=colour, width=20)
    for x, y in (nose, left, fold, tail):                                # round joints
        d.ellipse((x - 10, y - 10, x + 10, y + 10), fill=colour)
    return big.resize((64, 64), Image.LANCZOS)


def add(colour):
    big = Image.new("RGBA", (256, 256), (0, 0, 0, 0))
    d = ImageDraw.Draw(big)
    d.rounded_rectangle((108, 28, 148, 228), 12, fill=colour)
    d.rounded_rectangle((28, 108, 228, 148), 12, fill=colour)
    return big.resize((64, 64), Image.LANCZOS)


for skin in sorted(os.listdir(SKINS)):
    icons = os.path.join(SKINS, skin, "icons")
    theme_path = os.path.join(SKINS, skin, "theme.json")
    if not os.path.isfile(os.path.join(icons, "settings.png")) or not os.path.isfile(theme_path):
        continue
    px = Image.open(os.path.join(icons, "settings.png")).convert("RGBA")
    solid = Counter(c for c in px.getdata() if c[3] == 255)
    colour = solid.most_common(1)[0][0] if solid else (255, 255, 255, 255)
    with open(theme_path, encoding="utf-8") as f:
        theme = json.load(f)
    for name, draw in (("send", send), ("add", add)):
        draw(colour).save(os.path.join(icons, name + ".png"))
        theme["components"]["icon." + name] = {"icon": f"icons/{name}.png"}
    with open(theme_path, "w", encoding="utf-8", newline="\n") as f:
        json.dump(theme, f, indent=2, ensure_ascii=False)
        f.write("\n")
