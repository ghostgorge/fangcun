#!/bin/sh
# Build the APK without Gradle: native part, Java part, pack, sign.
#   packaging/android/build.sh WORK OUT.apk
# WORK is a folder for this script alone, it is made if it is not there.
# Needs ANDROID_HOME, ANDROID_NDK_HOME, a JDK, cmake, ninja, Python 3.13.
# Signed with $FANGCUN_KEYSTORE (password in $FANGCUN_KEYPASS), otherwise
# with a throw-away key, which Android takes for another author every time.
set -e
here=$(cd "$(dirname "$0")" && pwd)
mkdir -p "$1"; work=$(cd "$1" && pwd); out=$2
root=$(dirname "$(dirname "$here")")
deps="$work/deps"
api=24; target=35
sdk="$ANDROID_HOME/platforms/android-$target/android.jar"
tools=$(ls -d "$ANDROID_HOME"/build-tools/35* | sort -V | tail -1)
version=$(sed -n "s/^__version__ = '\(.*\)'/\1/p" "$root/__init__.py")
code=$(echo "$version" | awk -F. '{print $1 * 10000 + $2 * 100 + $3}')

[ -d "$deps/python-android" ] || "$here/../fetch.sh" android "$deps"
py="$deps/python-android"

echo "== native"
for abi in arm64-v8a x86_64; do
    cmake -S "$here/../native" -B "$work/$abi" -G Ninja \
        -DCMAKE_TOOLCHAIN_FILE="$ANDROID_NDK_HOME/build/cmake/android.toolchain.cmake" \
        -DANDROID_ABI=$abi -DANDROID_PLATFORM=android-$api \
        -DANDROID_SUPPORT_FLEXIBLE_PAGE_SIZES=ON \
        -DCMAKE_BUILD_TYPE=Release -DDEPS="$deps" > "$work/$abi.log" 2>&1 \
        || { tail -40 "$work/$abi.log"; exit 1; }
    cmake --build "$work/$abi" --target main
done

echo "== assets"
rm -rf "${work:?}/pack" "${work:?}/stage"
mkdir -p "$work/pack/assets" "$work/stage/common/python/lib"
stage="$work/stage"
python3 "$here/../stage.py" game "$stage/common/app" --pygame "$deps/pygame"
python3 "$here/../stage.py" stdlib "$py/stdlib" \
    "$stage/common/python/lib/python3.13"
(cd "$stage/common" && zip -q -r "$work/pack/assets/game.zip" .)
strip=$(ls "$ANDROID_NDK_HOME"/toolchains/llvm/prebuilt/*/bin/llvm-strip)
for abi in arm64-v8a x86_64; do
    to="$stage/$abi/python/lib/python3.13"; mkdir -p "$to"
    python3 "$here/../stage.py" stdlib "$py/lib-dynload/$abi" "$to/lib-dynload"
    (cd "$stage/$abi" && zip -q -r "$work/pack/assets/python-$abi.zip" .)
    mkdir -p "$work/pack/lib/$abi"
    cp "$py/jniLibs/$abi/libpython3.13.so" "$work/$abi/libmain.so" \
        "$work/pack/lib/$abi/"
    "$strip" --strip-unneeded "$work/pack/lib/$abi/libmain.so"
done

echo "== java"
rm -rf "${work:?}/classes" "${work:?}/res"; mkdir "$work/classes"
javac -nowarn -source 11 -target 11 -classpath "$sdk" -d "$work/classes" \
    $(find "$here/java" "$deps/SDL2/android-project/app/src/main/java" \
      -name '*.java') 2>&1 | grep -v "^Note:\|^warning:\|^[0-9]* warning" || true
[ -f "$work/classes/io/github/ghostgorge/fangcun/MainActivity.class" ]
"$tools/d8" --release --min-api $api --lib "$sdk" --output "$work/pack" \
    $(find "$work/classes" -name '*.class')

echo "== resources"
cp -r "$here/res" "$work/res"; mkdir "$work/res/mipmap-xxxhdpi"
cp "$here/../icons/icon.png" "$work/res/mipmap-xxxhdpi/ic_launcher.png"
cp "$here/../icons/android_bg.png" "$work/res/mipmap-xxxhdpi/ic_bg.png"
cp "$here/../icons/android_fg.png" "$work/res/mipmap-xxxhdpi/ic_fg.png"
"$tools/aapt2" compile --dir "$work/res" -o "$work/res.zip"
"$tools/aapt2" link -o "$work/bare.apk" -I "$sdk" \
    --manifest "$here/AndroidManifest.xml" \
    --min-sdk-version $api --target-sdk-version $target \
    --version-code "$code" --version-name "$version" "$work/res.zip"
(cd "$work/pack" && zip -q -r "$work/bare.apk" classes.dex lib assets)
"$tools/zipalign" -f -P 16 4 "$work/bare.apk" "$work/unsigned.apk"

echo "== sign"
if [ -z "$FANGCUN_KEYSTORE" ]; then
    FANGCUN_KEYSTORE="$work/throwaway.p12"; FANGCUN_KEYPASS=throwaway
    [ -f "$FANGCUN_KEYSTORE" ] || keytool -genkeypair -keyalg RSA \
        -keysize 2048 -validity 10000 -alias fangcun -storetype PKCS12 \
        -keystore "$FANGCUN_KEYSTORE" -storepass $FANGCUN_KEYPASS \
        -dname "CN=fangcun throwaway" 2> /dev/null
fi
export FANGCUN_KEYPASS
"$tools/apksigner" sign --ks "$FANGCUN_KEYSTORE" --ks-pass env:FANGCUN_KEYPASS \
    --ks-key-alias fangcun --out "$out" "$work/unsigned.apk"
"$tools/apksigner" verify --verbose "$out" | head -4
ls -l "$out"
