#!/bin/bash
# Run a TEST=1 build in the simulator and take pictures.
#   packaging/ios/try.sh APP SHOTS
set -e
app=$1; shots=$2; id=io.github.ghostgorge.fangcun
mkdir -p "$shots"
name=$(xcrun simctl list devices available | grep -oE "iPhone 1[5-9][^(]*" | head -1 | sed 's/ *$//')
echo "device: $name"
xcrun simctl boot "$name"; xcrun simctl bootstatus "$name" > /dev/null
xcrun simctl install booted "$app"
data=$(xcrun simctl get_app_container booted $id data)
log="$data/Documents/fangcun_save/startup.log"
xcrun simctl launch --terminate-running-process --stdout="$PWD/$shots/out.txt" \
    --stderr="$PWD/$shots/err.txt" booted $id
for k in $(seq 40); do
    sleep 2; grep -q "levels loaded: 102" "$log" 2>/dev/null && break
done
sleep 8; xcrun simctl io booted screenshot "$shots/1_title.png"
cat "$log" "$shots/out.txt" "$shots/err.txt" || true
grep -q "levels loaded: 102" "$log"

# The tests that play the game by touch, inside the app itself.  They need
# no window; the app ends when they are done.
for t in test_touch test_controls; do
    export SIMCTL_CHILD_SDL_VIDEODRIVER=dummy
    export SIMCTL_CHILD_FANGCUN_RUN="
import sys, traceback
from fangcun.ui import device
import runpy, os
try:
    runpy.run_module('fangcun.tools.$t', run_name='__main__')
except SystemExit as e:
    print('$t exit', e.code)
except BaseException:
    traceback.print_exc(file=sys.stdout)
os._exit(0)
"
    xcrun simctl launch --terminate-running-process \
        --stdout="$PWD/$shots/$t.txt" --stderr="$PWD/$shots/$t.err.txt" \
        booted $id
    for k in $(seq 60); do
        sleep 2; grep -qE "exit|Traceback" "$shots/$t.txt" 2>/dev/null && break
    done
    tail -5 "$shots/$t.txt"
done
grep -q "test_touch exit 0\|test_touch exit None" "$shots/test_touch.txt"
