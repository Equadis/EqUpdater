"""Add the speaker icons (a friend's message sound: on, and muted with a slash through) to the official skins, drawn in
each skin's own icon colour and registered as icon.sound and icon.muted. Nothing else is rebuilt."""
import json
import os
from collections import Counter

from PIL import Image, ImageDraw

SKINS = os.path.join(os.path.dirname(os.path.abspath(__file__)), "..", "..", "skins")


def speaker(colour, muted):
    big = Image.new("RGBA", (256, 256), (0, 0, 0, 0))
    d = ImageDraw.Draw(big)
    d.polygon([(28, 92), (76, 92), (136, 40), (136, 216), (76, 164), (28, 164)], fill=colour)
    for r in (40, 80):                                                   # two sound waves
        d.arc((136 - r, 128 - r, 136 + r, 128 + r), -48, 48, fill=colour, width=20)
    if muted:
        d.line((36, 28, 228, 228), fill=(0, 0, 0, 0), width=56)          # a gap, so the slash reads over the speaker
        d.line((36, 28, 228, 228), fill=colour, width=24)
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
    for name, muted in (("sound", False), ("muted", True)):
        speaker(colour, muted).save(os.path.join(icons, name + ".png"))
        theme["components"]["icon." + name] = {"icon": f"icons/{name}.png"}
    with open(theme_path, "w", encoding="utf-8", newline="\n") as f:
        json.dump(theme, f, indent=2, ensure_ascii=False)
        f.write("\n")
    print(skin, colour)
