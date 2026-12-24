#!/bin/bash
# Build the iOS app on a Mac with Xcode.
#   packaging/ios/build.sh WORK device|simulator
# WORK is a folder for this script alone, it is made if it is not there.
# Leaves WORK/fangcun.app, and for a device WORK/fangcun-ios.ipa, which has
# no signature of a developer: iOS only installs it after signing.
# With TEST=1 the simulator app also carries fangcun/tools and runs what
# $FANGCUN_RUN says.  Needs cmake and Python 3.13.
set -e
here=$(cd "$(dirname "$0")" && pwd)
mkdir -p "$1"; work=$(cd "$1" && pwd)
deps="$work/deps"
if [ "$2" = device ]; then
    sdk=iphoneos; arch=arm64; slice=ios-arm64
else
    sdk=iphonesimulator; arch=$(uname -m)     # the simulator is this Mac
    slice=ios-arm64_x86_64-simulator
fi
[ -d "$deps/Python.xcframework" ] || "$here/../fetch.sh" ios "$deps"

echo "== native"
cmake -S "$here/../native" -B "$work/$sdk" -G "Unix Makefiles" \
    -DCMAKE_BUILD_TYPE=Release \
    -DCMAKE_SYSTEM_NAME=iOS -DCMAKE_OSX_SYSROOT=$sdk \
    -DCMAKE_OSX_ARCHITECTURES=$arch -DCMAKE_OSX_DEPLOYMENT_TARGET=13.0 \
    -DTEST_HOOK=${TEST:-0} -DDEPS="$deps" > "$work/$sdk.log" 2>&1 \
    || { tail -40 "$work/$sdk.log"; exit 1; }
cmake --build "$work/$sdk" --target fangcun -j "$(sysctl -n hw.ncpu)" \
    > "$work/$sdk-build.log" 2>&1 \
    || { grep -E "error|rror:" "$work/$sdk-build.log" | head -40
         tail -20 "$work/$sdk-build.log"; exit 1; }
rm -rf "${work:?}/fangcun.app" "${work:?}/stdlib" "${work:?}/Payload"
app="$work/fangcun.app"
cp -R "$work/$sdk/fangcun.app" "$app"
plutil -lint "$app/Info.plist"

echo "== contents"
cp "$here"/../icons/AppIcon*.png "$app/"
python3 "$here/../stage.py" game "$app/app" --pygame "$deps/pygame" \
    $([ -n "$TEST" ] && echo --tools)
py="$deps/Python.xcframework"
mkdir -p "$app/Frameworks" "$app/python/lib"
rsync -a --exclude Headers "$py/$slice/Python.framework" "$app/Frameworks/"
rsync -a "$py/lib/python3.13/" "$work/stdlib/"
rsync -a "$py/$slice/lib-$arch/python3.13/" "$work/stdlib/"
python3 "$here/../stage.py" stdlib "$work/stdlib" "$app/python/lib/python3.13"

# Apple wants every extension module as a framework of its own; the script
# that comes with Python does that and signs "ad hoc".
export CODESIGNING_FOLDER_PATH="$app" PROJECT_DIR="$deps" \
    PLATFORM_FAMILY_NAME=iOS EXPANDED_CODE_SIGN_IDENTITY=- \
    EXPANDED_CODE_SIGN_IDENTITY_NAME="ad hoc" \
    PRODUCT_BUNDLE_IDENTIFIER=io.github.ghostgorge.fangcun
. "$py/build/utils.sh"
process_dylibs Python.xcframework python/lib/python3.13/lib-dynload \
    > "$work/dylibs.log" 2>&1 || { tail -20 "$work/dylibs.log"; exit 1; }
codesign --force --sign - --timestamp=none "$app/Frameworks/Python.framework"
codesign --force --sign - --timestamp=none "$app"
codesign --verify --deep "$app"
du -sh "$app"; ls "$app/Frameworks" | wc -l

if [ $sdk = iphoneos ]; then
    mkdir "$work/Payload"
    cp -R "$app" "$work/Payload/"
    (cd "$work" && zip -q -r -y -FS fangcun-ios.ipa Payload)
    ls -l "$work/fangcun-ios.ipa"
fi
