#!/bin/sh
# Builds the release binary and its archive in dist/. Needs `blood` on PATH.
set -eu
cd "$(dirname "$0")/.."

# The limit in docs/requirements.md: staying clearly smaller than dopbase is a reason Dopblood exists.
max_bytes=3000000

case "$(uname -s)-$(uname -m)" in
  Linux-x86_64)
    platform=linux-x64
    # Without this the binary uses the build machine's newest instructions and crashes on older CPUs.
    export BLOOD_CPU=generic ;;
  Linux-aarch64) platform=linux-arm64 ;;
  Darwin-arm64) platform=macos-arm64 ;;
  *) echo "There is no Dopblood release for $(uname -s) $(uname -m)." >&2; exit 1 ;;
esac

rm -rf dist
mkdir -p dist/files
blood build dopblood.main --release -o dist/dopblood
strip dist/dopblood
dist/dopblood --version

# AWS-LC and Blood are part of the binary, and their licenses ask for these files.
cp dist/dopblood LICENSE dist/files/
cp -R licenses dist/files/licenses
archive="dopblood-$platform.tar.gz"
tar -C dist/files -czf "dist/$archive" dopblood LICENSE licenses
rm -r dist/files

bytes=$(wc -c < "dist/$archive" | tr -d ' ')
echo "dist/$archive: $bytes bytes"
if [ "$bytes" -gt "$max_bytes" ]; then
  echo "The archive is over $max_bytes bytes." >&2
  exit 1
fi
