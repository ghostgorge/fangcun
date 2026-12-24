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

# The same again with a few taps, see tap.py: is the picture drawn in all of
# the screen's pixels, and do touches arrive in the right place?
rm -f "$data/Documents/tap.txt" "$log"
SIMCTL_CHILD_FANGCUN_RUN="$(cat "$(dirname "$0")/tap.py")" \
    xcrun simctl launch --terminate-running-process booted $id
for k in $(seq 45); do
    sleep 2; grep -q "tap done" "$data/Documents/tap.txt" 2>/dev/null && break
done
sleep 1; xcrun simctl io booted screenshot "$shots/2_tapped.png"
cat "$data/Documents/tap.txt"
long=$(sips -g pixelHeight "$shots/2_tapped.png" | awk '/pixelHeight/ {print $2}')
grep -q "^pixels $long " "$data/Documents/tap.txt"
grep -q "^scene play steps 1$" "$data/Documents/tap.txt"

# The tests that play the game by touch, inside the app itself.  They need
# no window.  What Python prints goes to the system log on iOS, so it is
# sent into a file instead.
result="$data/Documents/test.txt"
for t in test_touch test_controls; do
    export SIMCTL_CHILD_SDL_VIDEODRIVER=dummy
    export SIMCTL_CHILD_FANGCUN_RUN="
import os, runpy, sys, traceback
path = os.path.expanduser('~/Documents/test.txt')
sys.stdout = sys.stderr = open(path, 'w', buffering=1)
try:
    runpy.run_module('fangcun.tools.$t', run_name='__main__')
    print('$t exit 0')
except SystemExit as e:
    print('$t exit', e.code or 0)
except BaseException:
    traceback.print_exc()
    print('$t exit 1')
os._exit(0)
"
    rm -f "$result"
    xcrun simctl launch --terminate-running-process booted $id
    for k in $(seq 60); do
        sleep 2; grep -q "$t exit" "$result" 2>/dev/null && break
    done
    cp "$result" "$shots/$t.txt" || true
    tail -5 "$shots/$t.txt"
done
xcrun simctl shutdown all
grep -q "test_touch exit 0" "$shots/test_touch.txt"
grep -q "test_controls exit 0" "$shots/test_controls.txt"
