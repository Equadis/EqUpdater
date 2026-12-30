# How EqUpdater's windows are designed

A handful of rules, taken from Apple's Human Interface Guidelines and put in our own words, with what each one means here. The colours, rounding and pictures belong to the skins ([SKINNING.md](SKINNING.md)); this is about what goes on screen and how it behaves.

## Rules

1. **The player's things come first.** One title per page, one bright (primary) button per window, and everything else quieter. An icon that acts on a row stays in the background until the pointer or the keyboard is on that row.
2. **Say it once, briefly.** A line names a setting; it does not explain it. If the name needs help, the explanation goes behind a small *i*.
3. **Never hide a risk.** What an action destroys, what a mod can do, why something failed and when something is sent to a server are written on screen. A tooltip may add to a warning, never carry it.
4. **Group what belongs together.** A heading, then a card with one line per thing and a thin rule between lines. Name at the left, control at the right, so the eye runs down one edge.
5. **A control shows its state without colour alone.** A switch (one setting, on or off, at once) has its thumb left or right. A tick box is for picking several things from a list.
6. **Ask only when it matters.** A question's title says what happens, its text what it means, its button repeats the verb ("Switch to Forever"). Cancel is always called Cancel, is always there, and is what Escape does.
7. **Movement explains, then gets out of the way.** It shows where something came from or what changed. It is short, starts fast and slows down, can be interrupted, and never delays a click.
8. **Few sizes, few weights.** Order comes from size and weight: the title, then 17 for a heading, 15 for text, 13 for a note. Titles and buttons are semibold, nothing is thin, nothing is in capitals.
9. **Everything works from the keyboard.** Tab reaches every control, the ring shows where it is, and whatever a tooltip says to the pointer it says to the keyboard.

## Pieces

All in `equpdater/qtui/qml/EqUi/`.

| Piece | Use it for |
|---|---|
| `SkinSection` | a group: heading and card |
| `SkinRow` | one line of a group. `info` is the text behind the *i*, `note` stays visible. A control that does not fit beside its name goes under it |
| `SkinSwitchRow` | a line that is one switch; the whole line is clickable |
| `SkinInfo` | the small *i*: tooltip on hover and on keyboard focus |
| `SkinHeading` | a heading, with an optional `info` |
| `SkinToolTipArea` | a tooltip for any item. A description cut to one line gives its full text here |
| `SkinOverlay` | a window over the page: set `shown`, it fades and settles |
| `SkinPopup` | a menu or list |
| `SkinThumb` | the pill that slides under the chosen one of several |

## Movement

| What | Time |
|---|---|
| Hover, tooltip, icons waking up (`Style.quick`) | 120 ms |
| Menu, window, tab pill, switch, client thumb, folding (`Style.move`) | 180 ms |
| Covering the window before EqUpdater restarts for the other client | 220 ms |

Everything uses the out-cubic curve and starts from where the thing is now, so a second click turns it round instead of queueing. Both times are 0, and nothing moves, when "Animated background" is off, when the system asks for less motion, or while the window is minimised. Nothing here runs when nothing changes: there are no endless animations outside the background.

## Font

A skin that writes `"family": "default"` gets the first font of `DEFAULT_FONTS` (`equpdater/core/skin.py`) that the computer has: Segoe UI on Windows, else Open Sans (it ships in the Blizzard skin), Noto Sans or DejaVu Sans. All have Latin and Cyrillic letters. Chinese comes from Microsoft YaHei UI or Noto Sans SC. A font chosen in Settings wins over all of this.

Segoe UI because it is the only face on every Windows with a real semibold, clear small sizes and Cyrillic; Arial has neither the semibold nor the even rhythm, and the others looked at (Calibri, Verdana, Tahoma, Trebuchet, Bahnschrift) are too small, too wide or too particular. Apple's San Francisco may only be used on Apple's platforms.

To ship Inter (SIL Open Font License) later: put its static Regular, SemiBold and Bold files, named `Inter-….ttf`, and its licence, `Inter-OFL.txt`, in `fonts/`, and add `"inter"` to `BUNDLED_FONT_PREFIXES` in `equpdater/core/skin.py`. It is already first in the list, the start-up code registers it and the build packages it.

## Read

Apple, Human Interface Guidelines: [Motion](https://developer.apple.com/design/human-interface-guidelines/motion), [Alerts](https://developer.apple.com/design/human-interface-guidelines/alerts), [Offering help](https://developer.apple.com/design/human-interface-guidelines/offering-help), [Lists and tables](https://developer.apple.com/design/human-interface-guidelines/lists-and-tables), [Layout](https://developer.apple.com/design/human-interface-guidelines/layout), [Toggles](https://developer.apple.com/design/human-interface-guidelines/toggles), [Typography](https://developer.apple.com/design/human-interface-guidelines/typography).
