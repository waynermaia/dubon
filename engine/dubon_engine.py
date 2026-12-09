#!/usr/bin/env python3
"""Dubon engine: the live voice conversion pipeline.

    microphone -> 0.4 s chunks -> voice converter (RVC, over HTTP) -> virtual microphone
                                                                   -> headphone monitor (optional)

Audio I/O is done by the `dubon-audio` helper; the conversion itself is done by a local
w-okada voice changer server. This process glues them together, keeps the pipeline alive
(a watchdog restarts whatever dies or stalls) and exposes a small HTTP API on 127.0.0.1
for the menu bar app. Standard library only, so it runs on any Python 3.8+.
"""
import array
import base64
import http.client
import json
import os
import queue
import re
import signal
import subprocess
import threading
import time
import urllib.request
import uuid
from http.server import BaseHTTPRequestHandler, ThreadingHTTPServer
from urllib.parse import parse_qs, urlparse

HERE = os.path.dirname(os.path.abspath(__file__))
SUPPORT = os.path.expanduser(os.environ.get("DUBON_HOME", "~/Library/Application Support/Dubon"))
CONFIG_FILE = os.path.join(SUPPORT, "config.json")
STATE_FILE = os.path.join(SUPPORT, "state.json")   # last voice/pitch, to come back up on its own
PORT = int(os.environ.get("DUBON_PORT", "18990"))
AUDIO = os.environ.get("DUBON_AUDIO") or next(
    (p for p in (os.path.join(HERE, "dubon-audio"), os.path.join(HERE, "..", "build", "dubon-audio")) if os.path.exists(p)),
    "dubon-audio")

SINK = "uid:app.dubon.sink"          # hidden output of the Dubon driver; what is written here comes out of the mic
VMIC = r"^Dubon Microphone$"
BLACKHOLE = r"blackhole"             # supported as an alternative virtual microphone if it is installed
RATE = 48000

DEFAULTS = {
    "converter_dir": "~/Library/Application Support/Dubon/converter",
    "converter_url": "",             # empty: look for it on this machine
    "converter_port": 18888,
    "mic": "",                       # regex on the device name; empty: system default input
    "monitor": "",                   # regex on the device name; empty: system default output
    "voice_names": {},               # slot number -> display name
    "index_ratio": 0.5,
    "protect": 0.33,
    "f0_detector": "rmvpe",
}

opener = urllib.request.build_opener(urllib.request.ProxyHandler({}))   # never go through a proxy for localhost


def log(*a):
    print(time.strftime("%H:%M:%S"), *a, flush=True)


def load_json(path):
    try:
        with open(path) as f:
            return json.load(f)
    except Exception:
        return {}


def save_json(path, data):
    try:
        os.makedirs(os.path.dirname(path), exist_ok=True)
        with open(path + ".tmp", "w") as f:
            json.dump(data, f, indent=2, ensure_ascii=False)
        os.replace(path + ".tmp", path)
    except Exception as e:
        log("could not save", path, repr(e))


def config():
    return {**DEFAULTS, **load_json(CONFIG_FILE)}


# ---------------------------------------------------------------- voice converter

CONVERTER_LOCK = threading.Lock()    # one settings change at a time
_converter_url = None


def converter_info(url, timeout=3):
    """The converter's /info, or None if nothing that looks like the converter answers there."""
    try:
        info = json.loads(opener.open(url + "/info", timeout=timeout).read())
        return info if isinstance(info, dict) and "modelSlots" in info else None
    except Exception:
        return None


def find_converter(cfg):
    global _converter_url
    if _converter_url and converter_info(_converter_url):
        return _converter_url
    candidates = [cfg["converter_url"]] if cfg["converter_url"] else ["http://127.0.0.1:%d" % cfg["converter_port"]]
    if not cfg["converter_url"]:
        # the converter listens on every interface; the LAN address works when localhost:port is taken by something else
        for iface in ("en0", "en1"):
            ip = subprocess.run(["ipconfig", "getifaddr", iface], capture_output=True, text=True).stdout.strip()
            if ip:
                candidates.append("http://%s:%d" % (ip, cfg["converter_port"]))
    for url in candidates:
        if converter_info(url):
            _converter_url = url
            return url
    _converter_url = None
    return None


# The converter opens a window of its own and stops when that window program exits. Dubon
# drives the converter over HTTP and never needs the window, so this stands in for it.
WINDOW_STAND_IN = """#!/bin/sh
# Put here by Dubon in place of the voice converter's window program, so that the converter
# runs in the background with no window. It shows nothing and ends when the converter does.
# The original program is next to this file with ".window" added to its name: rename it
# back to get the window again.
while kill -0 "$PPID" 2>/dev/null; do sleep 5; done
"""


def hide_converter_window(d):
    """Swap the converter's window program for a stand-in that shows nothing.

    Safe to call every time. Returns True if it changed something, False if the stand-in was
    already there and None if the converter does not look the way this expects.
    """
    client = os.path.join(d, "MMVCServerSIO.app", "Contents", "MacOS", "voice-changer-native-client.app",
                          "Contents", "MacOS", "voice-changer-native-client")
    try:
        with open(client, "rb") as f:
            if f.read(len(WINDOW_STAND_IN) + 1) == WINDOW_STAND_IN.encode():
                return False
        os.replace(client, client + ".window")
        with open(client, "w") as f:
            f.write(WINDOW_STAND_IN)
        os.chmod(client, 0o755)
        return True
    except OSError as e:
        log("could not hide the converter window:", e)
        return None


CONVERTER_START = threading.Lock()    # one start at a time
START_WAIT = 180                      # seconds one request waits for a converter that is starting
STUCK_AFTER = 30 * 60                 # a copy that has not answered for this long is not going to
STARTING = "the voice converter is still starting (its first start downloads weights and takes a few minutes)"


def _seconds(etime):
    """ps prints elapsed time as [[dd-]hh:]mm:ss."""
    days, _, rest = etime.rpartition("-")
    parts = [int(x) for x in rest.split(":")]
    parts = [0] * (3 - len(parts)) + parts
    return int(days or 0) * 86400 + parts[0] * 3600 + parts[1] * 60 + parts[2]


def converter_copies(d):
    """Converters this engine (or an earlier one) started from folder d and that are still alive.

    Each is (process group, seconds alive). A copy is recognised by its launcher: `bash <d>/startHttp.command`
    leading a process group of its own, which is exactly how start_converter starts it. A converter someone
    started by hand does not look like that and is never touched.
    """
    launcher = "bash " + os.path.join(d, "startHttp.command")
    try:
        out = subprocess.run(["ps", "-axo", "pid=,pgid=,etime=,command="], capture_output=True, text=True, timeout=10).stdout
    except (OSError, subprocess.SubprocessError):
        return []
    copies = []
    for line in out.splitlines():
        f = line.split(None, 3)
        if len(f) == 4 and f[0] == f[1] and f[3].strip() == launcher:
            copies.append((int(f[0]), _seconds(f[2])))
    return copies


def stop_converter_copies(copies):
    for sig in (signal.SIGTERM, signal.SIGKILL):
        for group, _ in copies:
            try:
                os.killpg(group, sig)
            except OSError:
                pass                     # already gone
        time.sleep(2)


def tidy_converters(cfg):
    """More than one copy is never right: earlier versions could start one per request while the first was
    still loading, and the extra copies stay around for ever, using memory. Stop them all; one is started
    again when it is needed."""
    copies = converter_copies(os.path.expanduser(cfg["converter_dir"]))
    if len(copies) > 1:
        log("found %d copies of the voice converter running: stopping them all" % len(copies))
        stop_converter_copies(copies)


def ensure_converter(cfg):
    """URL of the running converter, starting it if needed."""
    url = find_converter(cfg)
    if url:
        return url
    if not CONVERTER_START.acquire(blocking=False):
        raise RuntimeError(STARTING)     # another request is already waiting for it: do not queue up behind it
    try:
        return find_converter(cfg) or start_converter(cfg)
    finally:
        CONVERTER_START.release()


def start_converter(cfg):
    """Start the converter unless a copy is already on its way up, then wait for it to answer.

    A converter can take minutes to answer on its first start, and a busy Mac can make a running one miss
    a check. Neither is a reason to start another copy: that only makes the Mac slower.
    """
    d = os.path.expanduser(cfg["converter_dir"])
    script = os.path.join(d, "startHttp.command")
    if not os.path.exists(script):
        raise RuntimeError("voice converter not found in %s (run scripts/setup-converter.sh)" % d)
    copies = converter_copies(d)
    if len(copies) > 1 or (copies and copies[0][1] > STUCK_AFTER):
        log("stopping %d cop%s of the voice converter that never answered" % (len(copies), "y" if len(copies) == 1 else "ies"))
        stop_converter_copies(copies)
        copies = []
    if copies:
        log("the voice converter was started %d s ago and has not answered yet: waiting for it" % copies[0][1])
    else:
        if hide_converter_window(d):
            log("the voice converter will run without its window")
        log("starting the voice converter in", d)
        out = open(os.path.join(SUPPORT, "converter.log"), "ab")
        subprocess.Popen(["bash", script], cwd=d, stdout=out, stderr=subprocess.STDOUT, stdin=subprocess.DEVNULL,
                         start_new_session=True, env={**os.environ, "PYTORCH_ENABLE_MPS_FALLBACK": "1"})
    for i in range(START_WAIT):
        time.sleep(1)
        url = find_converter(cfg)
        if url:
            return url
        if i % 5 == 4 and not converter_copies(d):
            raise RuntimeError("the voice converter stopped while it was starting (see converter.log)")
    raise RuntimeError(STARTING)


def converter_set(url, key, value):
    b = uuid.uuid4().hex
    body = ('--%s\r\nContent-Disposition: form-data; name="key"\r\n\r\n%s\r\n'
            '--%s\r\nContent-Disposition: form-data; name="val"\r\n\r\n%s\r\n--%s--\r\n' % (b, key, b, value, b)).encode()
    req = urllib.request.Request(url + "/update_settings", data=body,
                                 headers={"Content-Type": "multipart/form-data; boundary=" + b})
    opener.open(req, timeout=60).read()


def list_voices(cfg, url):
    """Every model slot of the converter that has a model loaded."""
    info = converter_info(url, timeout=10) or {}
    names = cfg["voice_names"]
    voices = []
    for slot in info.get("modelSlots", []):
        if not slot.get("modelFile"):
            continue
        i = str(slot.get("slotIndex"))
        voices.append({"id": i, "name": names.get(i) or slot.get("name") or "Voice " + i})
    return voices


# ---------------------------------------------------------------- audio devices

def which(kind, pattern):
    """Name of the input ('in') or output ('out') device a pattern resolves to, or ''."""
    if not pattern:
        return ""
    return subprocess.run([AUDIO, "which", kind, pattern], capture_output=True, text=True).stdout.strip()


def exact(name):
    return "^" + re.escape(name) + "$"


def list_devices():
    txt = subprocess.run([AUDIO, "list"], capture_output=True, text=True).stdout
    rows = [l.split("\t", 1) for l in txt.splitlines() if "\t" in l]
    return {"inputs": [n for k, n in rows if k == "in"], "outputs": [n for k, n in rows if k == "out"]}


def peak(pcm):
    a = array.array("h", pcm[:len(pcm) // 2 * 2])
    return max(abs(x) for x in a) if a else 0


# ---------------------------------------------------------------- live pipeline

class Live:
    CHUNK = 19200   # 0.4 s at 48 kHz: the smallest chunk the converter handles comfortably in real time

    def __init__(self):
        st = load_json(STATE_FILE)
        self.on = False
        self.voice = None
        self.tran = 0
        self.monitor = False                        # is the monitor actually playing?
        self.monitor_want = bool(st.get("monitor", False))
        self.isolate = bool(st.get("isolate", False))
        self.mic_name = ""
        self.monitor_name = ""
        self.vmic = ""
        self.on_preferred_mic = True
        self.procs = []
        self.sinks = []
        self.mon_proc = None
        self.paused = False                         # switching voice: conversion on hold
        self.stats = {"chunks": 0, "avg_ms": 0, "late": 0, "error": ""}
        self.mtx = threading.Lock()
        self.conv_lock = threading.Lock()
        self.stop_ev = threading.Event()
        self.last_ok = time.time()
        self.t_start = 0
        self.pending_since = None                   # converted voice was loud but has not reached the virtual mic yet
        self.got_audio = False                      # has the microphone delivered anything since the last start?
        self.vmic_seen = 0

    # -- converter settings

    def _settings(self, cfg, url, voice, tran):
        """Point the converter at a voice/pitch. Changing voice loads another model (2-10 s); the rest is instant."""
        with CONVERTER_LOCK:
            info = converter_info(url, timeout=10) or {}
            steps = []

            def put(k, v):
                t = time.time()
                converter_set(url, k, v)
                steps.append("%s=%.1fs" % (k, time.time() - t))

            if info.get("serverAudioStated") != 0:
                put("serverAudioStated", 0)         # the converter must not open audio devices itself
            if info.get("modelSlotIndex") != int(voice):
                put("modelSlotIndex", int(voice))
            if info.get("f0Detector") != cfg["f0_detector"]:
                put("f0Detector", cfg["f0_detector"])
            if info.get("inputSampleRate") != RATE:
                put("inputSampleRate", RATE)
            # the converter falls back to the model's defaults when the voice changes, so always reapply
            for k, v in (("tran", tran), ("indexRatio", cfg["index_ratio"]), ("protect", cfg["protect"])):
                put(k, v)
            log("converter settings: voice", voice, " ".join(steps))

    def _save(self):
        save_json(STATE_FILE, {"voice": self.voice, "tran": self.tran, "monitor": self.monitor_want, "isolate": self.isolate})

    # -- monitor (hear yourself)

    def _monitor_target(self, cfg):
        return which("out", cfg["monitor"] or "default")

    def _set_monitor(self, want, cfg):
        """Turn the headphone monitor on/off without touching anything else."""
        self.monitor_want = bool(want)
        if want and self.mon_proc is None:
            name = self._monitor_target(cfg)
            if name:
                p = subprocess.Popen([AUDIO, "out", exact(name)], stdin=subprocess.PIPE)
                self.mon_proc = p
                self.monitor_name = name
                self.procs.append(p)
                self.sinks.append(p)
        elif not want and self.mon_proc is not None:
            p, self.mon_proc = self.mon_proc, None
            self.sinks.remove(p)
            self.procs.remove(p)
            try:
                p.terminate()
            except Exception:
                pass
        self.monitor = self.mon_proc is not None

    def refresh_monitor(self):
        """The monitor device may have been plugged in after we started."""
        if self.on and self.monitor_want and not self.monitor and self.mtx.acquire(blocking=False):
            try:
                self._set_monitor(True, config())
            finally:
                self.mtx.release()

    # -- start / stop

    def start(self, voice, tran, monitor):
        cfg = config()
        with self.mtx:
            # already running: change only what changed, without dropping the audio
            if self.on and self.procs and all(p.poll() is None for p in self.procs):
                if voice != self.voice or tran != self.tran:
                    self.paused = True              # silence goes out while the model loads
                    try:
                        with self.conv_lock:        # wait for the chunk being converted
                            self._settings(cfg, ensure_converter(cfg), voice, tran)
                    finally:
                        self.voice = voice
                        self.tran = tran
                        self.last_ok = time.time()
                        self.pending_since = None
                        self.paused = False
                if bool(monitor) != self.monitor_want:
                    self._set_monitor(monitor, cfg)
                self._save()
                return
            self._stop()
            url = ensure_converter(cfg)
            self._settings(cfg, url, voice, tran)

            # microphone: the preferred one if it is plugged in, otherwise the system default
            name = which("in", cfg["mic"])
            self.on_preferred_mic = bool(name) or not cfg["mic"]
            self.mic_name = name or which("in", "default")
            if not self.mic_name:
                raise RuntimeError("no microphone found")

            # virtual microphone: the Dubon driver and/or BlackHole, whichever is installed
            dubon = bool(which("out", SINK))
            blackhole = bool(which("out", BLACKHOLE))
            if not (dubon or blackhole):
                raise RuntimeError("no virtual microphone found (install the Dubon driver: scripts/install.sh)")
            outs = []
            if dubon:
                outs.append(SINK)
            if blackhole:
                subprocess.run([AUDIO, "full", BLACKHOLE])   # call apps sometimes turn its volume down
                outs.append(BLACKHOLE)
            self.vmic = "dubon" if dubon else "blackhole"

            self.stats = {"chunks": 0, "avg_ms": 0, "late": 0, "error": ""}
            self.stop_ev = stop_ev = threading.Event()
            self.paused = False
            # "invp" captures through Apple's voice processing (native noise reduction / Voice Isolation)
            src = subprocess.Popen([AUDIO, "invp" if self.isolate else "in", exact(self.mic_name)],
                                   stdout=subprocess.PIPE, stdin=subprocess.DEVNULL)
            self.sinks = sinks = [subprocess.Popen([AUDIO, "out", rx], stdin=subprocess.PIPE) for rx in outs]
            # listen to the virtual microphone the way a call app does, to know the voice really gets there
            probe = subprocess.Popen([AUDIO, "in", VMIC if dubon else BLACKHOLE], stdout=subprocess.PIPE, stdin=subprocess.DEVNULL)
            self.procs = [src] + sinks + [probe]
            self.mon_proc = None
            self.monitor = False
            self._set_monitor(monitor, cfg)
            self.t_start = time.time()
            self.pending_since = None
            self.got_audio = False

            qin, qout = queue.Queue(maxsize=8), queue.Queue(maxsize=8)
            host = url.split("//")[1]

            def prober():
                while not stop_ev.is_set():
                    b = probe.stdout.read(9600)
                    if not b:
                        break
                    pk = peak(b)
                    self.stats["vmic_peak"] = pk
                    if pk > 100:
                        self.pending_since = None
                        self.vmic_seen = time.time()

            def reader():
                n = self.CHUNK * 2
                while not stop_ev.is_set():
                    b = src.stdout.read(n)
                    if not b:
                        break
                    self.got_audio = True
                    try:
                        qin.put_nowait(b)
                    except queue.Full:
                        self.stats["late"] += 1     # conversion is behind: drop instead of piling up delay

            def converter():
                conn = http.client.HTTPConnection(host, timeout=30)
                while not stop_ev.is_set():
                    try:
                        b = qin.get(timeout=0.5)
                    except queue.Empty:
                        continue
                    if self.paused:
                        continue                    # switching voice: discard what comes in
                    t = time.time()
                    body = json.dumps({"timestamp": 0, "buffer": base64.b64encode(b).decode()})
                    out = None
                    for attempt in (1, 2):          # the connection drops when the converter swaps models: retry once
                        try:
                            with self.conv_lock:
                                conn.request("POST", "/test", body, {"Content-Type": "application/json"})
                                out = base64.b64decode(json.loads(conn.getresponse().read())["changedVoiceBase64"])
                            break
                        except Exception as e:
                            conn.close()
                            conn = http.client.HTTPConnection(host, timeout=30)
                            if attempt == 2:
                                log("converter error:", repr(e))
                                self.stats["error"] = str(e)
                    if out is None:
                        continue
                    self.stats["error"] = ""
                    self.last_ok = time.time()
                    self.stats["in_peak"] = peak(b)
                    self.stats["out_peak"] = peak(out)
                    if self.stats["out_peak"] > 800 and self.pending_since is None:
                        self.pending_since = time.time()
                    ms = (time.time() - t) * 1000
                    c = self.stats["chunks"]
                    self.stats["avg_ms"] = round((self.stats["avg_ms"] * c + ms) / (c + 1))
                    self.stats["chunks"] = c + 1
                    qout.put(out)

            def writer():
                buf = []
                while len(buf) < 2 and not stop_ev.is_set():   # 2 chunks of pre-buffer against hiccups
                    try:
                        buf.append(qout.get(timeout=0.5))
                    except queue.Empty:
                        pass
                for b in buf:
                    self._write(b)
                while not stop_ev.is_set():
                    try:
                        self._write(qout.get(timeout=0.5))
                    except queue.Empty:
                        pass

            for f in (prober, reader, converter, writer):
                threading.Thread(target=f, daemon=True).start()
            self.on = True
            self.voice = voice
            self.tran = tran
            self.last_ok = time.time()
            self._save()

    def _write(self, pcm):
        for s in list(self.sinks):
            try:
                s.stdin.write(pcm)
                s.stdin.flush()
            except Exception:
                pass

    def _stop(self):
        self.stop_ev.set()
        for p in self.procs:
            try:
                p.terminate()
            except Exception:
                pass
        for p in self.procs:
            try:
                p.wait(timeout=2)
            except Exception:
                p.kill()
        self.procs = []
        self.sinks = []
        self.mon_proc = None
        self.monitor = False
        self.on = False

    def stop(self):
        with self.mtx:
            self._stop()

    def restart(self):
        """Full restart with the current voice (device or capture mode changed)."""
        v, t, m = self.voice, self.tran, self.monitor_want
        if v is not None:
            self.stop()
            self.start(v, t, m)

    def status(self):
        return {"on": self.on, "voice": self.voice, "tran": self.tran, "monitor": self.monitor,
                "monitor_want": self.monitor_want, "isolate": self.isolate, "switching": self.paused,
                "vmic": self.vmic, "mic": self.mic_name, "monitor_device": self.monitor_name,
                "chunk_ms": round(self.CHUNK * 1000 / RATE), **self.stats}


LIVE = Live()


def watchdog():
    """Keep the pipeline always on: start it at boot and restart it if anything dies or stalls."""
    tick = 0
    probe_restarts = 0
    while True:
        try:
            tick += 1
            cfg = config()
            dead = any(p.poll() is not None for p in LIVE.procs)
            age = time.time() - LIVE.t_start
            # No audio at all since the start almost always means macOS is still waiting for the user to
            # allow microphone access: the helper is blocked on that prompt, so restarting it would not help.
            waiting = LIVE.on and not dead and not LIVE.got_audio and age > 6
            if waiting:
                LIVE.stats["error"] = "no audio from the microphone: allow Dubon in System Settings > Privacy & Security > Microphone"
            stuck = LIVE.on and not LIVE.paused and time.time() - LIVE.last_ok > 6 and (LIVE.got_audio or age > 60)
            why = "off" if not LIVE.on else "a helper died" if dead else "conversion stalled" if stuck else ""
            if LIVE.on and not LIVE.on_preferred_mic and tick % 2 == 0 and which("in", cfg["mic"]):
                why = "preferred microphone connected"
            if tick % 2 == 0:
                LIVE.refresh_monitor()
            if time.time() - LIVE.vmic_seen < 10:
                probe_restarts = 0
            ps = LIVE.pending_since
            if LIVE.on and ps and time.time() - ps > 5 and time.time() - LIVE.t_start > 10 and probe_restarts < 3:
                probe_restarts += 1
                why = "converted voice is not reaching the virtual microphone"
            if why and not LIVE.mtx.locked():       # locked: someone is already (re)starting it
                log("restarting:", why, LIVE.stats)
                st = load_json(STATE_FILE)
                voice = LIVE.voice or st.get("voice")
                tran = LIVE.tran if LIVE.voice else int(st.get("tran", 0))
                if voice is None:
                    voices = list_voices(cfg, ensure_converter(cfg))
                    if not voices:
                        raise RuntimeError("no voice model loaded in the converter yet")
                    voice = voices[0]["id"]
                if LIVE.on:
                    LIVE.stop()                     # force a full restart (start() only applies changes while running)
                LIVE.start(str(voice), tran, LIVE.monitor_want)
        except Exception as e:
            LIVE.stats["error"] = str(e)
            log("watchdog:", repr(e))
        time.sleep(3)


# ---------------------------------------------------------------- local HTTP API

class Handler(BaseHTTPRequestHandler):
    def log_message(self, *a):
        pass

    def send(self, code, obj):
        body = json.dumps(obj, ensure_ascii=False).encode()
        self.send_response(code)
        self.send_header("Content-Type", "application/json; charset=utf-8")
        self.send_header("Content-Length", str(len(body)))
        self.end_headers()
        self.wfile.write(body)

    def local_only(self):
        """Refuse anything that is not a local client talking to us by our local name (blocks DNS rebinding)."""
        host = (self.headers.get("Host") or "").split(":")[0]
        if host not in ("127.0.0.1", "localhost"):
            self.send(403, {"error": "forbidden"})
            return False
        return True

    def do_GET(self):
        if not self.local_only():
            return
        path = urlparse(self.path).path
        try:
            if path == "/api/status":
                return self.send(200, LIVE.status())
            if path == "/api/voices":
                cfg = config()
                return self.send(200, list_voices(cfg, ensure_converter(cfg)))
            if path == "/api/devices":
                cfg = config()
                return self.send(200, {**list_devices(), "mic": cfg["mic"], "monitor": cfg["monitor"]})
            self.send(404, {"error": "not found"})
        except Exception as e:
            self.send(500, {"error": str(e)})

    def do_POST(self):
        if not self.local_only():
            return
        # a custom header cannot be sent cross-origin without a preflight we never answer,
        # so a web page cannot drive this API from the user's browser
        if self.headers.get("X-Dubon") != "1":
            return self.send(403, {"error": "forbidden"})
        u = urlparse(self.path)
        q = parse_qs(u.query, keep_blank_values=True)
        log("POST", self.path)
        try:
            if u.path == "/api/start":
                cfg = config()
                voice = q.get("voice", [""])[0]
                if voice not in [v["id"] for v in list_voices(cfg, ensure_converter(cfg))]:
                    return self.send(400, {"error": "unknown voice"})
                tran = max(-12, min(12, int(q.get("tran", ["0"])[0])))
                LIVE.start(voice, tran, q.get("monitor", ["0"])[0] == "1")
                return self.send(200, LIVE.status())
            if u.path == "/api/isolate":
                on = q.get("on", ["0"])[0] == "1"
                if on != LIVE.isolate:
                    LIVE.isolate = on
                    LIVE._save()
                    LIVE.restart()                  # the microphone is captured in a different way
                return self.send(200, LIVE.status())
            if u.path == "/api/devices":
                saved = load_json(CONFIG_FILE)
                for key in ("mic", "monitor"):      # a device name, or empty for the system default
                    if key in q:
                        saved[key] = exact(q[key][0]) if q[key][0] else ""
                save_json(CONFIG_FILE, saved)
                LIVE.restart()
                return self.send(200, LIVE.status())
            self.send(404, {"error": "not found"})
        except Exception as e:
            log("error:", repr(e))
            self.send(500, {"error": str(e)})


def main():
    os.makedirs(SUPPORT, exist_ok=True)

    def bye(*_):
        LIVE._stop()
        os._exit(0)

    signal.signal(signal.SIGTERM, bye)
    signal.signal(signal.SIGINT, bye)
    server = ThreadingHTTPServer(("127.0.0.1", PORT), Handler)
    tidy_converters(config())
    threading.Thread(target=watchdog, daemon=True).start()
    log("Dubon engine on http://127.0.0.1:%d (audio helper: %s)" % (PORT, AUDIO))
    server.serve_forever()


if __name__ == "__main__":
    main()
