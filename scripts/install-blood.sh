#!/bin/sh
# Installs the Blood version Dopblood is built with into the folder given as $1.
# Prints the folder to add to PATH. Blood also needs Clang: 16 or later, or 18 on Linux arm64.
set -eu

version=0.0.30
target=${1:?usage: install-blood.sh FOLDER}

# Pinned here, because a checksum downloaded next to the archive can be replaced with it.
case "$(uname -s)-$(uname -m)" in
  Linux-x86_64)
    platform=linux-x86_64
    sum=634709a5df3dcea0b6922ad6d48c426cfe92987f1457c4a13e678ab4915cf1ab ;;
  Linux-aarch64)
    platform=linux-arm64
    sum=db755c912a1de54152ba1cb7bebcc0cf7266356416df4f29e650df3bae96a387 ;;
  Darwin-arm64)
    platform=macos-arm64
    sum=302e8fa1c7cdf15822870f8c4577eb7fd1f4796f06beedba6f545f2ac55007ed ;;
  *) echo "Blood $version can't build Dopblood on $(uname -s) $(uname -m)." >&2; exit 1 ;;
esac

mkdir -p "$target"
archive="$target/blood.tar.gz"
curl -fsSL -o "$archive" \
  "https://github.com/anomalyco/blood/releases/download/v$version/blood-$version-$platform.tar.gz"
if command -v sha256sum >/dev/null 2>&1; then
  echo "$sum  $archive" | sha256sum -c - >/dev/null
else
  echo "$sum  $archive" | shasum -a 256 -c - >/dev/null
fi
tar -xzf "$archive" -C "$target"
rm "$archive"
dirname "$(find "$target" -maxdepth 4 -name blood -type f | head -1)"
