#!/bin/sh

set -e

BRANCH="${SPINE_BRANCH:-3.8}"
BASE="https://raw.githubusercontent.com/EsotericSoftware/spine-runtimes/$BRANCH/spine-ts"

cd "$(dirname "$0")"

mkdir -p spine

curl -fL -o spine/spine-player.js  "$BASE/build/spine-player.js"
curl -fL -o spine/spine-player.css "$BASE/player/css/spine-player.css"

chmod +x ba-wallpaper.py

echo "ok: spine-player ($BRANCH) installed into vendor/"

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
