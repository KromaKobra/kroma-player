#!/bin/sh
# From the repository root, with the Kroma interpreter on PATH.
set -eu
out=$(mktemp -d)
echo "$out"
export QT_QUICK_BACKEND=software QT_SCALE_FACTOR=1
for run in 1 2 3 4 5; do
    export QML_DISK_CACHE_PATH="$out/cache$run"
    for kind in cold warm; do
        CAPTURE="$out/$kind$run" python -m pytest -q tests/nocturne_capture.py
    done
done
python tests/summarize_nocturne.py "$out"
