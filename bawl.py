#!/usr/bin/env python3
import argparse
import glob
import http.server

import os.path
import os
import yaml

import re
import sys
import threading
import urllib.parse
import yaml
import cairo
import gi

import json
import signal
import socket

gi.require_version("Gtk", "3.0")
gi.require_version("Gdk", "3.0")
try:
    gi.require_version("WebKit2", "4.1")
except ValueError:
    gi.require_version("WebKit2", "4.0")
try:
    gi.require_version("GtkLayerShell", "0.1")
    from gi.repository import GtkLayerShell
except (ValueError, ImportError):
    GtkLayerShell = None

from gi.repository import Gdk, GLib, Gtk, WebKit2

IS_WAYLAND = Gdk.Display.get_default().__gtype__.name == "GdkWaylandDisplay"
from gi.repository import Gdk, GLib, Gtk, WebKit2  #

APP_DIR = os.path.dirname(os.path.realpath(__file__))
MODEL_DIR = ""
VOICE_FILES = {}

class Config:
    def __init__(self, filename):
        self.filename = filename
        try:
            with open(filename, "r") as file:
                self.data = yaml.safe_load(file) or {}
        except FileNotFoundError:
            self.data = {}

    def get(self, *keys):
        value = self.data

        for key in keys:
            value = value[key]

        return value

    def set(self, *keys, value):
        data = self.data

        for key in keys[:-1]:
            if key not in data:
                data[key] = {}

            data = data[key]

        data[keys[-1]] = value

    def save(self):
        with open(self.filename, "w") as file:
            yaml.safe_dump(
                self.data,
                file,
                default_flow_style=False,
                sort_keys=False
            )


    def apply(self):
        pass

config = Config(os.path.join(APP_DIR, "bawallpaper.yaml"))


def cfg(section, key, default=None):
    return config.data.get(section, {}).get(key, default)

def ConfigParams():
    cfg_model = cfg("model", "path")

    if not cfg_model:
        raise SystemExit("Model path is not configured")

    if not os.path.isabs(cfg_model):
        cfg_model = os.path.join(APP_DIR, cfg_model)

    cfg_model = os.path.realpath(cfg_model)
    print("Using model:", cfg_model)

    return cfg_model

def hypr_cursor(): #idk actually if this one works
    sig = os.environ.get("HYPRLAND_INSTANCE_SIGNATURE")
    if not sig:
        return None
    rt = os.environ.get("XDG_RUNTIME_DIR", "")
    for base in (f"{rt}/hypr/{sig}", f"/tmp/hypr/{sig}"):
        path = base + "/.socket.sock"
        if os.path.exists(path):
            break
    else:
        return None
    try:
        with socket.socket(socket.AF_UNIX, socket.SOCK_STREAM) as s:
            s.settimeout(0.05)
            s.connect(path)
            s.sendall(b"j/cursorpos")
            data = b""
            while chunk := s.recv(4096):
                data += chunk
        d = json.loads(data)
        return d["x"], d["y"]
    except (OSError, ValueError, KeyError):
        return None

class Handler(http.server.SimpleHTTPRequestHandler):
    def end_headers(self):
        self.send_header("Accept-Ranges", "bytes")
        super().end_headers()

    def do_GET(self):

        rng = self.headers.get("Range")
        path = self.translate_path(self.path)
        m = re.match(r"bytes=(\d*)-(\d*)$", rng or "")
        if m and os.path.isfile(path):
            size = os.path.getsize(path)
            if m.group(1) == "" and m.group(2):
                start, end = max(0, size - int(m.group(2))), size - 1
            else:
                start = int(m.group(1) or 0)
                end = min(int(m.group(2)) if m.group(2) else size - 1, size - 1)
            if start > end:
                self.send_error(416)
                return
            self.send_response(206)
            self.send_header("Content-Type", self.guess_type(path))
            self.send_header("Content-Range", f"bytes {start}-{end}/{size}")
            self.send_header("Content-Length", str(end - start + 1))
            self.end_headers()
            try:
                with open(path, "rb") as f:
                    f.seek(start)
                    self.wfile.write(f.read(end - start + 1))
            except (BrokenPipeError, ConnectionResetError):
                pass
            return
        super().do_GET()

    def translate_path(self, path):
        path = urllib.parse.unquote(path.split("?", 1)[0].split("#", 1)[0])
        if path.startswith("/voice/"):

            hit = VOICE_FILES.get(path[len("/voice/"):].lower())
            return hit or os.path.join(APP_DIR, "__denied__")
        if path.startswith("/model/"):
            base, rel = MODEL_DIR, path[len("/model/"):]
        else:
            base, rel = APP_DIR, path.lstrip("/") or "index.html"
        full = os.path.realpath(os.path.join(base, rel))
        if not full.startswith(os.path.realpath(base)):
            return os.path.join(base, "__denied__")
        return full

    def log_message(self, *args):
        pass


def _read_string(buf, pos):
    n, shift = 0, 0
    while True:
        b = buf[pos]; pos += 1
        n |= (b & 0x7F) << shift
        if not b & 0x80:
            break
        shift += 7
    if n <= 1:
        return "", pos
    return buf[pos:pos + n - 1].decode("utf8", "replace"), pos + n - 1


def spine_version(skel_path):
    with open(skel_path, "rb") as f:
        head = f.read(256)
    ver = re.compile(r"^(\d+)\.(\d+)")
    if head[:1] == b"{":
        m = re.search(r'"spine"\s*:\s*"(\d+\.\d+)', head.decode("utf8", "replace"))
        return m.group(1) if m else None
    try:
        m = ver.match(_read_string(head, 8)[0])
        if m and int(m.group(1)) >= 4:
            return f"{m.group(1)}.{m.group(2)}"
    except IndexError:
        pass
    try:
        m = ver.match(_read_string(head, _read_string(head, 0)[1])[0])
        if m:
            return f"{m.group(1)}.{m.group(2)}"
    except IndexError:
        pass
    return None


def runtime_for(model_dir, skel):
    v = spine_version(os.path.join(model_dir, skel))
    rt = "4.2" if v and v.startswith("4") else "3.8"
    if v not in (None, "3.8", "4.2"):
        print(f"skeleton version {v}, using runtime {rt}", flush=True)
    return rt


def atlas_pma(model_dir, atlas):
    try:
        with open(os.path.join(model_dir, atlas), encoding="utf8", errors="replace") as f:
            return "pma: true" in f.read()
    except OSError:
        return False

def find_first(directory, patterns):
    for pattern in patterns:
        hits = sorted(glob.glob(os.path.join(directory, pattern)))
        if hits:
            return os.path.basename(hits[0])
    return None


def find_voice_dir(model_dir, skel, explicit):

    char_id = os.path.basename(skel).split(".")[0].rsplit("_", 1)[0]
    #char_id = os.path.basename(model_dir).rsplit("_", 1)[0]
    roots = []

    if explicit:
        roots.append(os.path.realpath(explicit))

    assets_dir = os.path.dirname(os.path.dirname(model_dir))
    roots.append(os.path.join(assets_dir, "audio"))

    #debug
    cur = model_dir
    for _ in range(8):
        cur = os.path.dirname(cur)
        roots.append(os.path.join(
            cur, "MediaResources", "GameData", "Audio", "VOC_JP"
        ))

    target = ("JP_" + char_id).lower()

    for root in roots:
        if not os.path.isdir(root):
            continue

        if glob.glob(os.path.join(root, "*.ogg")):
            return root

        for name in os.listdir(root):
            candidate = os.path.join(root, name)

            if name.lower() == target and os.path.isdir(candidate):
                return candidate

    return None

def get_models(directory):
    models = []

    for name in os.listdir(directory):
        path = os.path.join(directory, name)

        if not os.path.isdir(path):
            continue

        if find_first(path, ["*.skel", "*.skel.bytes", "*.json"]) and \
           find_first(path, ["*.atlas", "*.atlas.txt"]):
            models.append(path)

    return sorted(models, key=lambda x: os.path.basename(x).casefold())

def switch_model(index):
    global MODEL_DIR, MODEL_INDEX
    global MODEL_LIST, args, query, port, view

    if not MODEL_LIST:
        return

    new_index = index % len(MODEL_LIST)
    new_model = MODEL_LIST[new_index]

    new_skel = find_first(
        new_model, ["*.skel", "*.skel.bytes", "*.json"]
    )
    new_atlas = find_first(
        new_model, ["*.atlas", "*.atlas.txt"]
    )

    if not new_skel or not new_atlas:
        print("Invalid model:", new_model)
        return

    MODEL_INDEX = new_index
    MODEL_DIR = new_model

    VOICE_FILES.clear()

    if not args.no_voice:
        vdir = find_voice_dir(
            MODEL_DIR, new_skel, args.voice_dir
        )

        if vdir:
            for filename in os.listdir(vdir):
                if filename.lower().endswith(".ogg"):
                    VOICE_FILES[filename.lower()] = os.path.join(
                        vdir, filename
                    )

    query["skel"] = new_skel
    query["atlas"] = new_atlas
    query["rt"] = runtime_for(new_model, new_skel)
    query["pma"] = "1" if (args.pma or atlas_pma(new_model, new_atlas)) else "0"
    query["voice"] = "1" if VOICE_FILES else "0"

    print(
        f"Model: {os.path.basename(MODEL_DIR)} "
        f"({MODEL_INDEX + 1}/{len(MODEL_LIST)})"
    )
    print("Voice:", len(VOICE_FILES))

    url = (
        f"http://127.0.0.1:{port}/index.html?"
        f"{urllib.parse.urlencode(query)}"
    )
    view.load_uri(url)

def main():
    GLib.set_prgname("ba-wallpaper")
    Gdk.set_program_class("ba-wallpaper")

    global MODEL_DIR, MODEL_LIST, MODEL_INDEX
    global args, query, port, view

    ap = argparse.ArgumentParser(description=__doc__)

    ap.add_argument("--model-dir", help="directory with .skel/.atlas/.png")
    ap.add_argument("--skel", help="skeleton file name inside model_dir")
    ap.add_argument("--atlas", help="atlas file name inside model_dir")
    ap.add_argument("--anim", help="idle animation name (default: Idle_01)")

    ap.add_argument("--monitor", type=int, default=0, help="monitor index")

    ap.add_argument("--bg", default="#1b2a3a", help="CSS background")
    ap.add_argument("--fit", choices=["cover", "contain"], default="cover",
                    help="cover: fill the screen and crop; contain: show everything")
    ap.add_argument("--zoom", type=float, default=1.0, help="extra zoom")
    ap.add_argument("--fx", type=float, default=0.5,
                    help="cover: horizontal focus, 0=left .. 1=right")
    ap.add_argument("--fy", type=float, default=0.3,
                    help="cover: vertical focus, 0=top .. 1=bottom")

    ap.add_argument("--pma", action="store_true", help="premultiplied alpha")
    ap.add_argument("--alpha", action="store_true", help="alpha")

    ap.add_argument("--voice-dir", help="VOC_JP dir (or JP_<ID> dir) with .ogg voice lines; "
                                        "default: auto-detect next to the model")
    ap.add_argument("--voice-volume", type=float, default=1.0, help="0..1")
    ap.add_argument("--intro", action="store_true",
                    help="play Start_Idle_01 (with its voice line) before the idle loop")

    ap.add_argument("--eye", type=float, default=1.0, help="gaze strength (0 = off)")
    ap.add_argument("--patmove", type=float, default=1.0,
                    help="how far the head follows the mouse while patting")
    ap.add_argument("--teye", help="gaze IK target bone (default: Touch_Eye)")
    ap.add_argument("--tpoint", help="head-pat IK target bone (default: Touch_Point)")
    ap.add_argument("--neck", type=float, default=2.5,
                    help="head tilt toward the cursor, degrees (0 = off)")
    ap.add_argument("--patr", type=float, default=1.0, help="size of the head-pat area")
    ap.add_argument("--debug", action="store_true", help="draw the headpat area")
    ap.add_argument("--eyel", help="left eye bone name (default: auto)")
    ap.add_argument("--eyer", help="right eye bone name (default: auto)")
    ap.add_argument("--neckbone", help="neck bone name (default: auto)")


    ap.add_argument("--click-through", action="store_true",
                    help="pass all mouse events to the desktop (disables clicks on the model)")

    ap.add_argument("--window", action="store_true",
                    help="debug: normal 1280x720 window with web inspector (right click)")

    ap.add_argument("--server-only", action="store_true",
                    help="debug: only print the URL, open it in a regular browser")

    ap.add_argument("--fps", type=int, default=60, help="frame cap, 0 = unlimited")
    ap.add_argument("--fps-idle", type=int, default=15, help="fps when unactive")
    ap.add_argument("--activity-timer", type=int, default=5000, help="define timer beetween unactivity (ms)")

    ap.add_argument("--webkit-opt", help="apply limits to gtkwebview2")

    g = ap.add_mutually_exclusive_group()
    g.add_argument("--slideshow", dest="slideshow", action="store_true")
    g.add_argument("--no-slideshow", dest="slideshow", action="store_false")

    g = ap.add_mutually_exclusive_group()
    g.add_argument("--below", dest="below", action="store_true")
    g.add_argument("--no-below", dest="below", action="store_false")

    g = ap.add_mutually_exclusive_group()
    g.add_argument("--no-hwaccel", dest="no_hwaccel", action="store_true")
    g.add_argument("--hwaccel", dest="no_hwaccel", action="store_false")


    g = ap.add_mutually_exclusive_group()
    g.add_argument("--no-voice", dest="no_voice", action="store_true")
    g.add_argument("--voice", dest="no_voice", action="store_false")

    ap.set_defaults(

        debug=cfg("Render", "debug", 0),
        monitor=cfg("Render", "monitor", 0),
        fit=cfg("Render", "fit", "cover"),
        zoom=cfg("Render", "zoom", 1.0),
        fx=cfg("Render", "fx", 0.5),
        fy=cfg("Render", "fy", 0.3),
        intro=cfg("Render", "intro", True),
        alpha=cfg("Render", "alpha", 0),

        fps=cfg("Render", "fps", 60),
        fps_idle=cfg("Render", "fps_idle", 15),
        activity_timer=cfg("Render", "activity_timer", 30000),

        slideshow=cfg("Render", "slideshow", False),
        below=cfg("Render", "below", False),
        no_hwaccel=cfg("Render", "no_hwaccel", False),

        voice_volume=cfg("Audio", "voice-volume", 1.0),
        no_voice=not cfg("Audio", "voice_on", True),
    )

    args = ap.parse_args()

    print("FPS: ", args.fps)
    print("FPS idle: ", args.fps_idle)
    print("Activity Timer: ", args.activity_timer)

    if not args.model_dir:
        curr_model = ConfigParams()
        MODEL_DIR = os.path.realpath(curr_model)
    else:
        MODEL_DIR = os.path.realpath(args.model_dir)

    MODEL_LIST = []
    MODEL_INDEX = 0

    if args.slideshow:
        MODELS_DIR = os.path.dirname(MODEL_DIR)
        MODEL_LIST = get_models(MODELS_DIR)

        if not MODEL_LIST:
            sys.exit("No valid models found")

        MODEL_INDEX = next(
            (i for i, path in enumerate(MODEL_LIST)
             if os.path.realpath(path) == MODEL_DIR),
            0
        )

    skel = args.skel or find_first(MODEL_DIR, ["*.skel", "*.skel.bytes", "*.json"])
    atlas = args.atlas or find_first(MODEL_DIR, ["*.atlas", "*.atlas.txt"])

    if not skel or not atlas:
        sys.exit(f"\nNo skeleton/atlas found in {MODEL_DIR}; maybe you should put assets into assets/models; or you can use --model-dir | --skel | --atlas")
    rt = runtime_for(MODEL_DIR, skel)
    if not os.path.exists(os.path.join(APP_DIR, "spine", rt, "spine-player.js")):
        sys.exit("\nspine/spine-player.js is missing, maybe you should run ./setup.sh first")

    print("runtime ver:", rt)

    voice_on = False

    if not args.no_voice:
        vdir = find_voice_dir(MODEL_DIR, skel, args.voice_dir)
        if vdir:
            for f in os.listdir(vdir):
                if f.lower().endswith(".ogg"):
                    VOICE_FILES[f.lower()] = os.path.join(vdir, f)
            voice_on = bool(VOICE_FILES)
        print(f"Voice: {len(VOICE_FILES)} files in {vdir}" if voice_on else
              "Voice: not found, "
              "try pass --voice-dir", flush=True)

    server = http.server.ThreadingHTTPServer(("127.0.0.1", 0), Handler)
    port = server.server_address[1]
    threading.Thread(target=server.serve_forever, daemon=True).start()

    query = {"skel": skel, "atlas": atlas, "bg": args.bg, "fit": args.fit,
             "zoom": args.zoom, "fx": args.fx, "fy": args.fy,
             "pma": "1" if (args.pma or atlas_pma(MODEL_DIR, atlas)) else "0",
             "rt": rt}

    def change_zoom(delta):
        query["zoom"] = max(0.1, min(5.0, float(query["zoom"]) + delta))

        print(f"Zoom: {query['zoom']:.2f}")

        url = (
            f"http://127.0.0.1:{port}/index.html?"
            f"{urllib.parse.urlencode(query)}"
        )
        view.load_uri(url)

    if args.anim:
        query["anim"] = args.anim

    query.update({"voice": "1" if voice_on else "0", "vvol": args.voice_volume,
                  "intro": "1" if args.intro else "0"})
    query.update({"eye": args.eye, "neckdeg": args.neck, "patr": args.patr,
                  "patmove": args.patmove})
    if args.debug:
        query["dbg"] = "1"
    for key, val in (("eyel", args.eyel), ("eyer", args.eyer), ("neck", args.neckbone),
                     ("teye", args.teye), ("tpoint", args.tpoint)):
        if val:
            query[key] = val

    query.update({"fps": args.fps})
    query.update({"fps_idle": args.fps_idle})
    query.update({"alpha": "0" if args.alpha else "1"})
    query.update({"debug": "0" if args.debug else "1"})

    url = f"http://127.0.0.1:{port}/index.html?{urllib.parse.urlencode(query)}"

    print("url:", url, flush=True)

    if args.server_only:
        print("Open the url in your browser, press F12 for the console. Ctrl+C stop")
        try:
            threading.Event().wait()
        except KeyboardInterrupt:
            return

    display = Gdk.Display.get_default()
    monitor = display.get_monitor(args.monitor) or display.get_primary_monitor()
    geo = monitor.get_geometry()

    win = Gtk.Window()
    win.set_title("ba-wallpaper")

    def on_key_press(widget, event):  #probably didn't work in wayland
        key = event.keyval

        if args.slideshow:
            if key == Gdk.KEY_Right:
                switch_model(MODEL_INDEX + 1)
                return True

            if key == Gdk.KEY_Left:
                switch_model(MODEL_INDEX - 1)
                return True

        if key in (
            Gdk.KEY_plus,
            Gdk.KEY_equal,
            Gdk.KEY_KP_Add
        ):
            change_zoom(0.1)
            return True

        if key in (
            Gdk.KEY_minus,
            Gdk.KEY_KP_Subtract
        ):
            change_zoom(-0.1)
            return True

        return False

    win.connect("key-press-event", on_key_press)

    if args.window:
        win.set_default_size(1280, 720)
    elif IS_WAYLAND and GtkLayerShell and GtkLayerShell.is_supported():

        GtkLayerShell.init_for_window(win)
        GtkLayerShell.set_namespace(win, "ba-wallpaper")
        GtkLayerShell.set_layer(win, GtkLayerShell.Layer.BACKGROUND)
        GtkLayerShell.set_monitor(win, monitor)
        for edge in (GtkLayerShell.Edge.TOP, GtkLayerShell.Edge.BOTTOM,
                     GtkLayerShell.Edge.LEFT, GtkLayerShell.Edge.RIGHT):
            GtkLayerShell.set_anchor(win, edge, True)
        GtkLayerShell.set_exclusive_zone(win, -1)
        GtkLayerShell.set_keyboard_mode(win, GtkLayerShell.KeyboardMode.NONE)
    elif IS_WAYLAND:
        win.set_decorated(False)
        win.set_default_size(geo.width, geo.height)
    else:
        win.set_decorated(False)
        win.set_type_hint(Gdk.WindowTypeHint.DESKTOP)
        win.set_skip_taskbar_hint(True)
        win.set_skip_pager_hint(True)

        if args.below:
            win.set_keep_below(True)
        else:
            win.set_keep_below(False)

        win.stick()
        win.set_default_size(geo.width, geo.height)
        win.move(geo.x, geo.y)

    if args.webkit_opt: #actually idk if this helps, I tried but seems nothing changes
        try:

            WebKit2.WebContext.get_default().set_cache_model(WebKit2.CacheModel.DOCUMENT_VIEWER)
        except (AttributeError, TypeError):
            pass
        try:
            mps = WebKit2.MemoryPressureSettings()
            mps.set_memory_limit(300)
            mps.set_poll_interval(5)
            WebKit2.WebContext.set_memory_pressure_settings(mps)
        except (AttributeError, TypeError):
            pass

    view = WebKit2.WebView()
    settings = view.get_settings()
    settings.set_enable_webgl(True)

    settings.set_media_playback_requires_user_gesture(False)  # seems not too helpfull
    settings.set_media_playback_allows_inline(True)

    if not args.no_hwaccel:
        settings.set_hardware_acceleration_policy(WebKit2.HardwareAccelerationPolicy.ALWAYS)
    else:
        settings.set_hardware_acceleration_policy(WebKit2.HardwareAccelerationPolicy.NEVER)

    settings.set_enable_developer_extras(args.window)

    view.connect("load-failed", lambda v, ev, uri, err: print("load-failed:", uri, err.message, flush=True))
    view.set_background_color(Gdk.RGBA(0, 0, 0, 1))
    win.add(view)

    ucm = view.get_user_content_manager()
    ucm.register_script_message_handler("log")

    def on_message(_mgr, result):
        val = result.get_js_value() if hasattr(result, "get_js_value") else result
        print("JS: ", val.to_string(), flush=True)

    ucm.connect("script-message-received::log", on_message)

    if args.click_through and not args.window:

        win.connect("realize", lambda w: w.input_shape_combine_region(cairo.Region()))

    def run_js(code):
        try:
            view.evaluate_javascript(code, -1, None, None, None, None)  # 4.1
        except (AttributeError, TypeError):
            view.run_javascript(code, None, None)  # 4.0


    if not args.window:
        if not IS_WAYLAND:
            pointer = display.get_default_seat().get_pointer()
            get_cursor = lambda: pointer.get_position()[1:]
        elif os.environ.get("HYPRLAND_INSTANCE_SIGNATURE"):
            get_cursor = hypr_cursor
        else:
            get_cursor = lambda: None
        last = [None]

        def poll_pointer():
            pos = get_cursor()
            if pos and pos != last[0]:
                last[0] = pos
                nx = (pos[0] - geo.x) / geo.width
                ny = (pos[1] - geo.y) / geo.height
                run_js(f"window.setPointer && setPointer({nx:.4f},{ny:.4f})")
            return True

        GLib.timeout_add(33, poll_pointer)

    if IS_WAYLAND and not args.window:
        GLib.unix_signal_add(GLib.PRIORITY_DEFAULT, signal.SIGUSR1,
                             lambda: switch_model(MODEL_INDEX + 1) or True)
        GLib.unix_signal_add(GLib.PRIORITY_DEFAULT, signal.SIGUSR2,
                             lambda: switch_model(MODEL_INDEX - 1) or True)

    win.connect("destroy", Gtk.main_quit)
    view.load_uri(url)
    win.show_all()

    try:
        Gtk.main()
    finally:
        server.shutdown()


if __name__ == "__main__":
    main()
