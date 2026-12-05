## bawallpaper-linux
Interactive Blue Archive L2D wallpapers for Linux-based systems.

[![preview](https://i.imageupload.app/2c8b7eab05b8af2e706f.gif)](https://imageupload.app/en/i/2c8b7eab05b8af2e706f)

## Requirements (example for Debian/Ubuntu)
```bash
sudo apt install python3 python3-gi python3-gi-cairo python3-cairo python3-yaml \
    gir1.2-gtk-3.0 gir1.2-webkit2-4.1
```
Sound (optional)
```bash
sudo apt install gstreamer1.0-plugins-base gstreamer1.0-plugins-good gstreamer1.0-pulseaudio
```

Only for Wayland
```bash
sudo apt install libgtk-layer-shell0 libgtk-layer-shell-dev gir1.2-gtklayershell-0.1
```

## Installation
For running wallpapers you need assets and spine runtime and then two options.

### Automatic
You can just run ./setup.sh script which automatically download assets them from respectZ repository and spine runtime, all assets needs ~3GB free disk space to be installed.
### Manual
To get game assets you can use this [tool](https://github.com/respectZ/blue-archive-viewer).
Then put models into the assets folder where script located (example: "assets/models/koharu_home") and audio ("assets/audio/JP_Koharu")

Also you need to get javascript spine runtime (ver 3.8 and 4.2), unpack them into spine folder (example: "spine/3.8/.." and "spine/4.2/..")
## Usage
Simply run ./bawl.py If you want you can add this into your WM/DE autostart settings.

This will use bawallpaper.yaml config file in the same directory which you should configure for yourself, for example to choose character model or edit settings.

Otherwise you can use arguments (exaple: ./bawl.py --model-dir assets/models/koharu_home --fps 45)
There a lot params and you can check them in the script itself starting from line ~350 but here some majority params:
 ```bash
./bawl.py --model-dir (specifies directory with an model, audio directory will be detected automatically)
./bawl.py --voice-dir (specifies directory with voice files, useful if voice didn't work in some models)

./bawl.py --slideshow (enable controls arrows and "+", "-" which allow load next and previous models without exiting. + and - allows you to change zoom))
./bawl.py --intro (enable intro playback. (default: true))

./bawl.py --no-voice (disable voice)
./bawl.py --voice-volume (default: 0.65)

./bawl.py --fps (fps for the render, affects the CPU/GPU usage (default: 45))
./bawl.py --fps-idle (fps for inactivity (idk if this actually works properly))

./bawl.py --no-hwaccel (disable hardware acceleration)

./bawl.py --below (window below other windows)

./bawl.py --fit (cover or contain)
./bawl.py --zoom (zoom strenght (default: 1.0))
./bawl.py --fx, --fy (position (default --fx 0.5, --fy 0.3))

./bawl.py --monitor (specifies which monitor should be used (default: 0))

./bawl.py --debug (enable some debug features and spine controls)
 ```

## Perfomance & Info
A lot of models might be unusable in the default state so you should use config or params to configure correct placement for your resolution. But notice that some models also might be oversaturated or have some bugs.

If you can't run this with your system python because you don't have some modules and they aren't in distribution repo's, create venv and after installing required modules you can run ./bawl.py with python from this venv.

This app uses GTK WebKit with Javascript Spine runtime so it probably not good choice for low-ram and low-end cpu PC.

Requiments:
- 512MB RAM
- CPU usage depends on the FPS (I had ~5% CPU on Intel Core i5 11300H with 60 FPS)

It works fine on all X-server based WMs but probably not all Wayland-based WMs. I don't use Wayland so the only tested DE/WM was KDE Plasma and it works flawlessly fine (except slideshow didn't works for now). There also hyprland implementation but don't know if it works.

Huge thanks to Svdex (or respectZ) for [blue-archive-viewer](https://github.com/respectZ/blue-archive-viewer) and game assets.
