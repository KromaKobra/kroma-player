#!/bin/sh
# Reference pictures of the interface, which each phase of
# docs/quilt/theme-migration.md compares against. From the repository root,
# with the Kroma interpreter on PATH:
#
#     sh tests/capture-reference.sh DIR
#
# DIR/app is tests/capture-nocturne.sh: the window in dark and light, following
# a cover in each mode, and with Ambient off, five times over with its
# measurements. DIR/showcase is scripts/preview-quilt --showcase --capture.
# Keep DIR outside the repository.
#
# Not offscreen: Qt's software renderer draws Quilt's icons, knobs and spinners
# unclipped (docs/quilt/theme.md). The desktop is a KWin of its own that draws
# into memory, so no window opens on yours. It has a session bus of its own
# that starts no services, so nothing reaches your desktop through one either,
# and Qt's generic platform theme keeps your desktop's fonts and colours out of
# the pictures.
set -eu
out=${1:?usage: sh tests/capture-reference.sh DIR}
if [ -z "${KROMA_REFERENCE_BUS-}" ]; then
    bus=$(mktemp)
    trap 'rm -f "$bus"' EXIT
    cat >"$bus" <<'EOF'
<!DOCTYPE busconfig PUBLIC "-//freedesktop//DTD D-Bus Bus Configuration 1.0//EN"
 "http://www.freedesktop.org/standards/dbus/1.0/busconfig.dtd">
<busconfig>
  <type>session</type>
  <listen>unix:tmpdir=/tmp</listen>
  <policy context="default">
    <allow send_destination="*" eavesdrop="true"/>
    <allow eavesdrop="true"/>
    <allow own="*"/>
  </policy>
</busconfig>
EOF
    KROMA_REFERENCE_BUS=1 dbus-run-session --config-file="$bus" -- sh "$0" "$@"
    exit
fi
mkdir -p "$out"
socket=kroma-reference-$$
kwin_wayland --virtual --no-lockscreen --socket "$socket" --width 1920 --height 1200 \
    >"$out/kwin.log" 2>&1 &
kwin=$!
trap 'kill "$kwin" 2>/dev/null || true' EXIT
waited=0
until [ -S "${XDG_RUNTIME_DIR:?}/$socket" ]; do
    [ "$waited" -lt 100 ] || { cat "$out/kwin.log"; exit 1; }
    sleep 0.1
    waited=$((waited + 1))
done
unset DISPLAY
export WAYLAND_DISPLAY="$socket" QT_QPA_PLATFORM=wayland QT_QPA_PLATFORMTHEME=generic KROMA_TEST_ONSCREEN=1
sh tests/capture-nocturne.sh "$out/app"
python scripts/preview-quilt --showcase --capture "$out/showcase" --platform wayland
{ git rev-parse HEAD; git status --short; } >"$out/revision"
