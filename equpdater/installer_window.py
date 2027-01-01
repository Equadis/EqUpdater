"""The installer's window: the Bubbles sea, rising bubbles that pop under the pointer, a yellow percentage and a
pill-shaped bar. Plain Tk, so the installer stays small; the background is cut from the skin's art when the installer is
built (``tools/build_v3.py``) and is a flat colour when it is not there."""

from __future__ import annotations

import os
import random
import tkinter as tk

WIDTH, HEIGHT = 480, 270
BACKGROUND = "setup-bg.png"

SEA = "#081a35"
YELLOW = "#eec626"
TEXT = "#eee9dc"
TRACK = "#0d2a55"
TRACK_EDGE = "#3f6ea8"
BUBBLE = "#8fc4ee"

BAR_LEFT, BAR_RIGHT, BAR_Y, BAR_HEIGHT = 60, 420, 196, 26
FRAME_MS = 30
BUBBLES = 22


def pill(left: float, right: float, height: float) -> tuple:
    """The end points of a round-capped line that draws a stadium from ``left`` to ``right``: flat top and bottom, half
    circles at the sides. A stadium is never shorter than it is tall."""
    r = height / 2
    return left + r, max(left + r, right - r)


def eased(shown: float, target: float, waiting: bool) -> float:
    """The next value on screen. It glides to what is really done, and while a step reports nothing (``waiting``) it
    creeps on, never reaching 100% before the work has."""
    if waiting and target < 1:
        target = max(target, min(0.97, shown + 0.0015))
    step = max((target - shown) * 0.12, 0.004)
    return min(target, shown + step) if target > shown else shown


class InstallerWindow:
    def __init__(self, root: tk.Tk, title: str, resources: str = ""):
        self.root = root
        self.target, self.shown, self.waiting = 0.0, 0.0, False
        c = self.canvas = tk.Canvas(root, width=WIDTH, height=HEIGHT, bg=SEA, highlightthickness=0, bd=0)
        c.pack()
        path = os.path.join(resources, BACKGROUND)
        if os.path.isfile(path):
            self._image = tk.PhotoImage(master=root, file=path)          # kept: Tk drops an unreferenced image
            c.create_image(0, 0, image=self._image, anchor="nw")
        self.bubbles = [self._bubble(random.uniform(0, HEIGHT)) for _ in range(BUBBLES)]
        self._shadowed(WIDTH / 2, 56, f"Installing {title}", ("Segoe UI", 17, "bold"), TEXT)
        self.percent = self._shadowed(WIDTH / 2, 138, "0%", ("Segoe UI", 38, "bold"), YELLOW)
        for height, colour in ((BAR_HEIGHT, TRACK_EDGE), (BAR_HEIGHT - 4, TRACK)):
            inset = (BAR_HEIGHT - height) / 2
            x0, x1 = pill(BAR_LEFT + inset, BAR_RIGHT - inset, height)
            c.create_line(x0, BAR_Y, x1, BAR_Y, width=height, capstyle="round", fill=colour)
        self.fill = c.create_line(0, 0, 0, 0, width=BAR_HEIGHT - 8, capstyle="round", fill=YELLOW, state="hidden")
        self.status = self._shadowed(WIDTH / 2, 236, "Starting…", ("Segoe UI", 10), TEXT)
        c.bind("<Motion>", self._pop)
        c.bind("<Button-1>", self._blow)
        self._tick()

    def _shadowed(self, x, y, text, font, colour) -> tuple:
        return (self.canvas.create_text(x + 1, y + 2, text=text, font=font, fill="#020a1a"),
                self.canvas.create_text(x, y, text=text, font=font, fill=colour))

    def _say(self, items: tuple, text: str) -> None:
        for item in items:
            self.canvas.itemconfigure(item, text=text)

    def _bubble(self, y, x=None, size=None) -> list:
        r = size or random.uniform(2.5, 9)
        x = random.uniform(0, WIDTH) if x is None else x
        item = self.canvas.create_oval(x - r, y - r, x + r, y + r, outline=BUBBLE, width=1)
        return [item, x, y, r, random.uniform(0.35, 1.3)]

    def _place(self, b: list) -> None:
        item, x, y, r, _speed = b
        self.canvas.coords(item, x - r, y - r, x + r, y + r)

    def _pop(self, event) -> None:
        for b in self.bubbles:
            if (b[1] - event.x) ** 2 + (b[2] - event.y) ** 2 <= (b[3] + 6) ** 2:
                b[1], b[2] = random.uniform(0, WIDTH), HEIGHT + random.uniform(10, 80)
                self._place(b)

    def _blow(self, event) -> None:
        for _ in range(5):
            b = self._bubble(event.y + random.uniform(-8, 8), event.x + random.uniform(-14, 14), random.uniform(2, 6))
            self.bubbles.append(b)
        for item, *_rest in self.bubbles[:-60]:                          # clicking cannot pile them up for ever
            self.canvas.delete(item)
        del self.bubbles[:-60]

    def progress(self, fraction: float, text: str, waiting: bool = False) -> None:
        self.target = max(self.target, min(1.0, fraction))
        self.waiting = waiting
        self._say(self.status, text)

    def _tick(self) -> None:
        for b in self.bubbles:
            b[2] -= b[4]
            if b[2] + b[3] < 0:
                b[1], b[2] = random.uniform(0, WIDTH), HEIGHT + random.uniform(0, 40)
            self._place(b)
        self.shown = eased(self.shown, self.target, self.waiting)
        self._say(self.percent, f"{int(self.shown * 100 + 1e-6)}%")
        if self.shown > 0:
            x0, x1 = pill(BAR_LEFT + 4, BAR_LEFT + 4 + (BAR_RIGHT - BAR_LEFT - 8) * self.shown, BAR_HEIGHT - 8)
            self.canvas.coords(self.fill, x0, BAR_Y, max(x1, x0 + 0.1), BAR_Y)
            self.canvas.itemconfigure(self.fill, state="normal")
        self.root.after(FRAME_MS, self._tick)
