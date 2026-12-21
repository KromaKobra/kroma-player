#!/bin/sh
# From the repository root, with the Kroma interpreter on PATH.
#
#     sh tests/capture-nocturne.sh [DIR]
#
# Into DIR, or a fresh temporary directory, which it prints. Offscreen, it draws
# with Qt Quick's software renderer. In a desktop (KROMA_TEST_ONSCREEN=1, as
# tests/capture-reference.sh runs it) it draws as the application does.
set -eu
out=${1:-$(mktemp -d)}
mkdir -p "$out"
echo "$out"
export QT_SCALE_FACTOR=1
if [ "${KROMA_TEST_ONSCREEN-}" != 1 ]; then
    export QT_QUICK_BACKEND=software
fi
for run in 1 2 3 4 5; do
    export QML_DISK_CACHE_PATH="$out/cache$run"
    for kind in cold warm; do
        CAPTURE="$out/$kind$run" python -m pytest -q tests/nocturne_capture.py
    done
done
python tests/summarize_nocturne.py "$out"
