#!/bin/sh

set -e

cd "$(dirname "$0")"

mkdir -p spine/3.8 spine/4.2 assets/models assets/audio

B38="https://raw.githubusercontent.com/EsotericSoftware/spine-runtimes/3.8/spine-ts"
curl -fL -o spine/3.8/spine-player.js  "$B38/build/spine-player.js"
curl -fL -o spine/3.8/spine-player.css "$B38/player/css/spine-player.css"

V42="${SPINE42_VERSION:-4.2.61}"
tmp=$(mktemp -d)
curl -fL "https://registry.npmjs.org/@esotericsoftware/spine-player/-/spine-player-$V42.tgz" \
  | tar xz -C "$tmp" package/dist/iife/spine-player.js package/dist/spine-player.css
cp "$tmp/package/dist/iife/spine-player.js"  spine/4.2/
cp "$tmp/package/dist/spine-player.css"      spine/4.2/
rm -rf "$tmp"

echo "ok: spine-player installed into spine/"

echo "getting assets from respectZ github..."


git clone --depth 1 --filter=blob:none --sparse \
    https://github.com/respectZ/blue-archive-viewer.git ba-viewer

cd ba-viewer

git sparse-checkout set \
    public/data/jp/Android \
    public/data/jp/MediaResources/GameData/Audio/VOC_JP

cp -a public/data/jp/Android/. ../assets/models/
cp -a public/data/jp/MediaResources/GameData/Audio/VOC_JP/. ../assets/audio/

cd ..

rm -rf ba-viewer

echo "ok: models and audio installed"
