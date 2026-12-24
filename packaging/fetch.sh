#!/bin/sh
# Download and unpack what the phone apps are built from.
#   packaging/fetch.sh ios|android OUT
set -e
what=$1; out=$2
here=$(cd "$(dirname "$0")" && pwd)
mkdir -p "$out/dl"; out=$(cd "$out" && pwd)

get() {          # get FILE SHA256 URL...   (servers are tried in turn)
    f="$out/dl/$1"; sum=$2; shift 2
    for try in 1 2 3 4 5; do
        for url in "$@"; do
            [ -f "$f" ] || curl -fsSL --retry 3 -m 300 -o "$f" "$url" || true
            if [ -f "$f" ]; then
                have=$( (sha256sum "$f" 2>/dev/null || shasum -a 256 "$f") | cut -d' ' -f1)
                [ "$have" = "$sum" ] && return 0
                echo "wrong checksum for $url: $have" >&2; rm -f "$f"
            fi
        done
        sleep $((try * 3))
    done
    echo "could not get $f" >&2; exit 1
}
unpack() { rm -rf "${out:?}/$1"; mkdir "$out/$1"; tar xzf "$out/dl/$2" -C "$out/$1" --strip-components 1; }

gh=https://github.com
get SDL2.tar.gz 8b8d4aef2038533da814965220f88f77d60dfa0f32685f80ead65e501337da7f $gh/libsdl-org/SDL/releases/download/release-2.30.11/SDL2-2.30.11.tar.gz
get SDL2_ttf.tar.gz 0b2bf1e7b6568adbdbc9bb924643f79d9dedafe061fa1ed687d1d9ac4e453bfd $gh/libsdl-org/SDL_ttf/releases/download/release-2.24.0/SDL2_ttf-2.24.0.tar.gz
get SDL2_mixer.tar.gz cb760211b056bfe44f4a1e180cc7cb201137e4d1572f2002cc1be728efd22660 $gh/libsdl-org/SDL_mixer/releases/download/release-2.8.1/SDL2_mixer-2.8.1.tar.gz
get pygame.tar.gz 6a5dd68af93a11ba6eb35c971fa220bf253cebf63b1f54cbe697b30fae9c7c72 $gh/pygame/pygame/archive/refs/tags/2.6.1.tar.gz
for t in SDL2 SDL2_ttf SDL2_mixer pygame; do unpack $t $t.tar.gz; done

if [ "$what" = ios ]; then
    get python-ios.tar.gz d1f95f95137a4b91dc0cbe9b99ddfc0a78918dde883c7fbe7147074a5e715274 \
        $gh/beeware/Python-Apple-support/releases/download/3.13-b13/Python-3.13-iOS-support.b13.tar.gz
    rm -rf "${out:?}/Python.xcframework"
    tar xzf "$out/dl/python-ios.tar.gz" -C "$out" Python.xcframework
else
    a=com/chaquo/python/target/3.13.9-0/target-3.13.9-0
    rm -rf "${out:?}/python-android"; mkdir "$out/python-android"
    while read -r part sum; do
        get python-android-$part.zip $sum \
            https://maven-central.storage-download.googleapis.com/maven2/$a-$part.zip \
            https://repo1.maven.org/maven2/$a-$part.zip \
            https://repo.maven.apache.org/maven2/$a-$part.zip
        to="$out/python-android"
        [ $part = stdlib ] && to="$to/stdlib"
        unzip -q -o "$out/dl/python-android-$part.zip" -d "$to"
    done <<PARTS
arm64-v8a c19f39fecada0b3932ab7a61b0f214c1212068cbbae0dc22c2afa38a4f354b8e
x86_64 f9f2e36b08e60e92bcdd201eea4aff5ba13681b7b425ce24e0a140eca626674d
stdlib 6172dfdaa0e89dc051936790a511d81debbae66bf9f3a95ea255290e9b0b3aca
PARTS
fi
