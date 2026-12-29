#!/usr/bin/env bash
# Launch a packaged EqUpdater AppImage for real (window, first frame, clean exit) inside a distribution container,
# with that distribution's own GLib, GIO modules (dconf, gvfs) and GTK installed, as on a GNOME desktop.
#
#     appimage_launch.sh /path/to/EqUpdater.AppImage
#
# Fails when the program aborts, draws no frame, or a system module cannot load into the bundled libraries
# ("undefined symbol"), or when the environment for the game would name the package. Run by .github/workflows/appimage.yml; needs root, installs packages.
set -u

APPIMAGE=$(readlink -f "$1")

install_packages() {
    if command -v apt-get >/dev/null; then
        export DEBIAN_FRONTEND=noninteractive
        apt-get update -qq && apt-get install -y -qq xvfb xauth dbus dbus-x11 libgl1 libegl1 libgl1-mesa-dri libfontconfig1 \
            libfreetype6 libxkbcommon0 libxkbcommon-x11-0 libdbus-1-3 fonts-dejavu-core gvfs dconf-gsettings-backend \
            libgtk-3-bin libwayland-client0 libwayland-cursor0 libwayland-egl1 weston >/dev/null
    elif command -v dnf >/dev/null; then
        dnf install -y -q xorg-x11-server-Xvfb xorg-x11-xauth dbus-daemon dbus-x11 mesa-dri-drivers libglvnd-glx \
            libglvnd-egl fontconfig freetype libxkbcommon libxkbcommon-x11 dejavu-sans-fonts gvfs dconf gtk3 \
            libwayland-client libwayland-cursor libwayland-egl weston >/dev/null
    elif command -v pacman >/dev/null; then
        pacman -Syu --noconfirm --needed -q xorg-server-xvfb xorg-xauth dbus mesa libglvnd fontconfig libxkbcommon \
            libxkbcommon-x11 ttf-dejavu gvfs dconf gtk3 wayland weston >/dev/null
    else
        zypper -q --non-interactive install xorg-x11-server-Xvfb xauth dbus-1 dbus-1-daemon dbus-1-tools Mesa-libGL1 Mesa-libEGL1 \
            Mesa-dri fontconfig libfreetype6 libxkbcommon0 libxkbcommon-x11-0 dejavu-fonts gvfs dconf libgtk-3-0 \
            libwayland-client0 libwayland-cursor0 libwayland-egl1 weston >/dev/null
    fi
}

install_packages || { echo "FAIL: could not install the test packages"; exit 2; }
. /etc/os-release
echo "== $PRETTY_NAME"

work=$(mktemp -d)
cd "$work" || exit 2
"$APPIMAGE" --appimage-extract >/dev/null || { echo "FAIL: could not extract $APPIMAGE"; exit 2; }
echo "== libraries at the top of the package"
ls squashfs-root/usr/bin/_internal | grep -F .so | tr '\n' ' '; echo

export XDG_RUNTIME_DIR="$work/run"; mkdir -p -m 700 "$XDG_RUNTIME_DIR"
Xvfb :99 -screen 0 1280x900x24 >xvfb.log 2>&1 & xvfb=$!
weston --backend=headless-backend.so --socket=wl-test >weston.log 2>&1 & weston=$!
sleep 3
if [ ! -S "$XDG_RUNTIME_DIR/wl-test" ]; then            # newer weston names the backend without ".so"
    weston --backend=headless --socket=wl-test >weston.log 2>&1 & weston=$!
    sleep 3
fi

failed=0
launch() {                                              # launch <name> <VAR=value>...
    local name=$1; shift
    local data="$work/$name"; mkdir -p "$data"
    env APPDIR="$work/squashfs-root" EQU3_DATA_DIR="$data" EQU3_OFFLINE=1 EQU3_NO_SETUP=1 \
        EQUPDATER_NO_LANGUAGE_PROMPT=1 EQU3_ALLOW_MULTI=1 EQU3_MARKS="$data/marks.json" EQU3_EXIT_AFTER_MS=15000 \
        XDG_CURRENT_DESKTOP=zorin:GNOME "$@" \
        timeout 90 dbus-run-session -- "$work/squashfs-root/AppRun" >"$data.log" 2>&1
    local code=$? why=""
    [ "$code" -eq 0 ] || why="exit $code"
    grep -q interactive_ms "$data/marks.json" 2>/dev/null || why="$why; no first frame"
    ! grep -q "undefined symbol" "$data.log" || why="$why; undefined symbol"
    echo "== $name: ${why:-ok}"
    sed 's/^/   /' "$data.log" | head -60
    cat "$data"/logs/*crash* 2>/dev/null | head -40
    [ -z "$why" ] || failed=1
}

launch x11 DISPLAY=:99 QT_QPA_PLATFORM=xcb
launch x11-gtk3-theme DISPLAY=:99 QT_QPA_PLATFORM=xcb QT_QPA_PLATFORMTHEME=gtk3
if [ -S "$XDG_RUNTIME_DIR/wl-test" ]; then
    launch wayland WAYLAND_DISPLAY=wl-test XDG_SESSION_TYPE=wayland QT_QPA_PLATFORM=wayland
    launch desktop-default DISPLAY=:99 WAYLAND_DISPLAY=wl-test XDG_SESSION_TYPE=wayland
else
    echo "== FAIL: no headless Wayland compositor"; cat weston.log; failed=1
fi

# The AppImage file itself (its runtime, AppRun, the bootloader): what it would hand Wine names nothing of its own.
if APPIMAGE_EXTRACT_AND_RUN=1 QT_QPA_PLATFORM=offscreen timeout 90 "$APPIMAGE" --self-test="$work/selftest.json" >selftest.log 2>&1; then
    echo "== self-test: ok"
else
    echo "== self-test: FAILED"; cat selftest.log selftest.json 2>/dev/null; failed=1
fi

kill "$xvfb" "$weston" 2>/dev/null
exit "$failed"
