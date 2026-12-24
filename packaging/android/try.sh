#!/bin/bash
# Install the APK on a running emulator, play a little by touch, take
# pictures.   packaging/android/try.sh APK SHOTS
set -e
apk=$1; shots=$2; app=io.github.ghostgorge.fangcun
mkdir -p "$shots"
shot() { adb exec-out screencap -p > "$shots/$1.png"; }
log() { adb shell cat /data/data/$app/files/fangcun_save/startup.log; }
finish() {
    adb logcat -d > "$shots/logcat.txt" || true
    grep -E " (python|SDL|fangcun|AndroidRuntime|DEBUG|libc) *:| ANR " \
        "$shots/logcat.txt" | tail -60
}
trap finish EXIT
adb root; adb wait-for-device; sleep 3
adb shell settings put global window_animation_scale 0
adb shell settings put global hide_error_dialogs 1   # the launcher is slow here
adb shell settings put secure immersive_mode_confirmations confirmed
adb install "$apk"
adb logcat -c
adb shell am start -W -n $app/.MainActivity
for k in $(seq 30); do
    sleep 2
    log 2>/dev/null | grep -q "levels loaded: 102" && break
done
log
log | grep -q "levels loaded: 102"
sleep 6; shot 1_title
size=$(adb exec-out screencap -p | python3 -c "
import struct, sys
d = sys.stdin.buffer.read(24); print(*struct.unpack('>II', d[16:24]))")
echo "screen $size"
# a point of the game's 1280x800 picture on this screen
at() { python3 -c "
W, H = map(int, '$size'.split()); s = min(W / 1280, H / 800)
print(int((W - 1280 * s) / 2 + $1 * s), int((H - 800 * s) / 2 + $2 * s))"; }
# The machine draws without a graphics card, so everything takes long.
adb shell input tap $(at 640 400); sleep 20; shot 2_level
adb shell input swipe $(at 640 400) $(at 440 400) 150; sleep 3; shot 3_left
adb shell input swipe $(at 640 400) $(at 640 600) 150; sleep 3; shot 4_down
adb shell input swipe $(at 640 400) $(at 440 400) 2500; shot 5_held
adb shell input keyevent KEYCODE_HOME; sleep 3
adb shell am start -W -n $app/.MainActivity; sleep 5; shot 6_again
adb shell input keyevent KEYCODE_BACK; sleep 12; shot 7_back
adb shell pidof $app
# a second start must not unpack again, and must find the progress
adb shell am force-stop $app; adb shell am start -W -n $app/.MainActivity
sleep 10; shot 8_second_start
log | tail -8
adb shell ls -R /data/data/$app/files/fangcun_save | head
! grep -q CRASH <(log)
