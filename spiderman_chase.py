#!/usr/bin/env python3
"""
Spider-Man-style cinematic chase — stock footage + simulated POV + synthesized
SFX/music + deep-voice narration. Vertical 9:16, ~91s.

    python spiderman_chase.py

Story:
    ESB rooftop -> sees armored-van robbers -> mask on -> swinging POV chase ->
    catches van, rips the back door off, punches the driver, steers them into a
    construction sand pile -> jumps clear at the last second.

All music/SFX are synthesized locally (numpy). No copyrighted audio.
"""

import asyncio
import os
import random
import subprocess
import wave
from pathlib import Path

import numpy as np
import requests
from PIL import Image, ImageFilter

from moviepy import VideoFileClip, concatenate_videoclips

import config
from config import TEMP_DIR, OUTPUT_DIR, VIDEO_CODEC, VIDEO_FPS, VIDEO_PIXFMT, VIDEO_BITRATE

SR = 44100
W, H = 1080, 1920


def _norm(x: np.ndarray) -> np.ndarray:
    p = np.max(np.abs(x))
    return x / p if p > 1e-9 else x

DEEP_VOICE = "en-US-ChristopherNeural"
POLICE_VOICE = "en-US-GuyNeural"
DRIVER_VOICE = "en-US-EricNeural"

SCENES = [
    # (name, dur, motion, clips, queries)
    ("esb_wide",      7.0, "push_in", 1, ["new york city skyline", "empire state building", "manhattan skyline night"]),
    ("ledge_look",    6.0, "drift",    1, ["city from above night", "skyscrapers from above aerial", "looking down from skyscraper"]),
    ("van_getaway",   6.0, "fast_pan", 1, ["armored truck", "security van driving", "police car lights night"]),
    ("mask_on",       5.0, "shake",    1, ["city neon night", "times square night", "neon city street"]),
    ("leap",          5.0, "descend",  2, ["aerial city buildings", "drone flying over city night", "city canyons aerial"]),
    ("swing_a",       8.0, "swing",    2, ["aerial city night lights", "flying over city night", "new york night aerial"]),
    ("swing_b",       8.0, "swing",    2, ["drone city flythrough", "city skyscrapers aerial", "skyscraper city buildings"]),
    ("swing_c",       8.0, "swing",    2, ["city highway aerial night", "bridge city aerial", "traffic aerial night"]),
    ("chase_catch",   9.0, "fast_pan", 1, ["car chase night city", "racing car street", "car speeding street night"]),
    ("rip_door",      6.0, "shake",    1, ["van driving street", "delivery van street", "busy city street traffic"]),
    ("fight",         6.0, "shake",    1, ["city traffic street night", "street cars night", "car headlights street"]),
    ("steer_lot",     6.0, "fast_pan", 1, ["construction site sand", "gravel pile", "sand excavation site"]),
    ("crash",         5.0, "crash",    1, ["dust explosion", "sand dust explosion", "construction debris dust"]),
    ("landing",       6.0, "push_in",  1, ["new york skyline sunrise", "manhattan golden hour", "city skyline sunrise aerial"]),
]

# ── Narration (deep voice) + shouts ──────────────────────────────
VO_LINES = [
    (0.0, "From the tallest tower in the city, a guardian watches.", DEEP_VOICE, "-25Hz", "-5%"),
    (14.0, "An armored van. Robbers, on the run.", DEEP_VOICE, "-25Hz", "-5%"),
    (20.0, "Time to work.", DEEP_VOICE, "-25Hz", "-5%"),
    (25.0, "He throws himself off the ledge.", DEEP_VOICE, "-25Hz", "-5%"),
    (31.0, "And becomes the wind itself.", DEEP_VOICE, "-25Hz", "-5%"),
    (51.0, "Street after street. He closes in.", DEEP_VOICE, "-25Hz", "-5%"),
    (60.0, "One kick. The back door rips clean off.", DEEP_VOICE, "-25Hz", "-5%"),
    (67.0, "The driver never sees him coming.", DEEP_VOICE, "-25Hz", "-5%"),
    (77.0, "He steers them into a mountain of sand.", DEEP_VOICE, "-25Hz", "-5%"),
    (82.0, "And slips out, just before impact.", DEEP_VOICE, "-25Hz", "-5%"),
    (88.5, "Just another day, in the city that never sleeps.", DEEP_VOICE, "-25Hz", "-5%"),
]

SHOUT_LINES = [
    (54.0, "Freeze! Stop! This is the police!", POLICE_VOICE, "+0Hz", "+30%"),
    (69.0, "What the...? No! No! No!", DRIVER_VOICE, "+12Hz", "+20%"),
    (81.5, "Suspects down! Suspects down!", POLICE_VOICE, "+0Hz", "+30%"),
]

# ── Stock fetching ───────────────────────────────────────────────

def _pexels_search(query: str, count: int = 4) -> list[dict]:
    if not config.PEXELS_API_KEY:
        return []
    params = {"query": query, "per_page": count, "size": "large"}
    try:
        r = requests.get("https://api.pexels.com/videos/search",
                         headers={"Authorization": config.PEXELS_API_KEY},
                         params=params, timeout=30)
        r.raise_for_status()
        out = []
        for v in r.json().get("videos", []):
            for f in v.get("video_files", []):
                w, h = f.get("width", 0), f.get("height", 0)
                if w >= 720 and h >= 1280 and f.get("link"):
                    out.append({"url": f["link"], "w": w, "h": h})
                    break
        random.shuffle(out)
        return out
    except Exception as e:
        print(f"    Pexels query '{query}' failed: {e}")
        return []


def _download(url: str, name: str) -> Path | None:
    out = TEMP_DIR / name
    if out.exists() and out.stat().st_size > 1024:
        return out
    try:
        r = requests.get(url, stream=True, timeout=120)
        r.raise_for_status()
        with open(out, "wb") as fh:
            for chunk in r.iter_content(8192):
                fh.write(chunk)
        return out if out.stat().st_size > 1024 else None
    except Exception as e:
        print(f"    Download failed: {e}")
        return None


def fetch_scene_clips(scene: tuple, scenes_dir: Path) -> list[Path]:
    name, dur, motion, clips, queries = scene
    got = []
    for q in queries:
        for item in _pexels_search(q, count=3):
            slug = q.replace(" ", "_")[:30]
            path = _download(item["url"], f"{name}_{len(got):02d}_{slug}.mp4")
            if path and path not in got:
                got.append(path)
            if len(got) >= clips:
                return got
    return got


# ── Voice generation (edge-tts) ──────────────────────────────────

async def _tts(text: str, out: Path, voice: str, pitch: str, rate: str):
    import edge_tts
    c = edge_tts.Communicate(text, voice, rate=rate, pitch=pitch, volume="+0%")
    with open(out, "wb") as f:
        async for chunk in c.stream():
            if chunk["type"] == "audio":
                f.write(chunk["data"])


def make_voice_lines() -> dict[str, Path]:
    import time
    from moviepy import AudioFileClip
    lines = {}
    for at, text, voice, pitch, rate in VO_LINES + SHOUT_LINES:
        key = f"{voice}|{text[:24]}".replace(" ", "_").replace("?", "").replace("!", "").replace("'", "")
        out = TEMP_DIR / f"spider_vo_{key}.mp3"
        if not out.exists():
            asyncio.run(_tts(text, out, voice, pitch, rate))
        lines[(at, text)] = (out, AudioFileClip(str(out)).duration)
        time.sleep(0.2)
    return lines


# ── Audio synthesis ──────────────────────────────────────────────

def _env(dur: float, a: float, r: float) -> np.ndarray:
    n = int(dur * SR)
    e = np.ones(n, dtype=np.float64)
    na, nr = int(a * SR), int(r * SR)
    na = min(na, n)
    nr = min(nr, n)
    if na + nr > n:
        nr = max(0, n - na)
    if na > 0:
        e[:na] = np.linspace(0, 1, na)
    if nr > 0:
        e[-nr:] *= np.linspace(1, 0, nr)
    return e


def _lowpass(x: np.ndarray, fc: float) -> np.ndarray:
    a = 1 - np.exp(-2 * np.pi * fc / SR)
    y = np.empty_like(x)
    acc = 0.0
    for i in range(len(x)):
        acc += a * (x[i] - acc)
        y[i] = acc
    return y


def _filt_sweep(x: np.ndarray, fc0: float, fc1: float, log=True) -> np.ndarray:
    """One-pole lowpass with linear/exponential cutoff sweep."""
    n = len(x)
    if log:
        cut = np.exp(np.linspace(np.log(max(fc0, 20)), np.log(max(fc1, 20)), n))
    else:
        cut = np.linspace(max(fc0, 20), max(fc1, 20), n)
    y = np.empty(n)
    acc = 0.0
    for i in range(n):
        a = 1 - np.exp(-2 * np.pi * cut[i] / SR)
        acc += a * (x[i] - acc)
        y[i] = acc
    return y


def noise(dur: float, seed: int = 0) -> np.ndarray:
    rng = np.random.default_rng(seed)
    return rng.standard_normal(int(dur * SR)).astype(np.float64)


def whoosh(dur=1.1, down=True, seed=1) -> np.ndarray:
    n = int(dur * SR)
    x = noise(dur, seed)
    if down:
        y = _filt_sweep(x, 9000, 150)
    else:
        y = _filt_sweep(x, 150, 9000)
    e = np.sin(np.pi * np.linspace(0, 1, n)) ** 2
    return y * e * 0.9


def punch(dur=0.22, seed=2) -> np.ndarray:
    n = int(dur * SR)
    t = np.arange(n) / SR
    body = np.sin(2 * np.pi * (100 - 50 * t) * t) * np.exp(-t * 18)
    hit = noise(dur, seed) * np.exp(-t * 60) * 0.4
    return (body + hit) * 1.0


def metal_rip(dur=1.6, seed=3) -> np.ndarray:
    n = int(dur * SR)
    t = np.arange(n) / SR
    f = 350 + 1400 * (t / dur) ** 2
    vib = 1 + 0.02 * np.sin(2 * np.pi * 27 * t)
    saw = 2 * ((f * vib * t) % 1) - 1
    saw2 = 2 * ((f * vib * 1.006 * t) % 1) - 1
    screech = _filt_sweep((saw + saw2) * 0.5 + noise(dur, seed) * 0.6, 6000, 12000)
    return screech * _env(dur, 0.05, 0.4) * 0.55


def brake(dur=1.1, seed=4) -> np.ndarray:
    n = int(dur * SR)
    t = np.arange(n) / SR
    f = np.linspace(2600, 3800, n)
    vib = 1 + 0.06 * np.sin(2 * np.pi * 31 * t)
    sq = np.sign(np.sin(2 * np.pi * f * vib * t))
    y = _filt_sweep(sq + noise(dur, seed) * 0.5, 9000, 4000)
    return y * _env(dur, 0.03, 0.55) * 0.4


def crash(dur=3.5, seed=5) -> np.ndarray:
    n = int(dur * SR)
    t = np.arange(n) / SR
    boom = np.sin(2 * np.pi * (70 - 35 * t) * t) * np.exp(-t * 5) * 1.4
    dust = _filt_sweep(noise(dur, seed), 3000, 200) * np.exp(-t * 1.4) * 1.2
    crack = noise(0.25, seed + 9) * _env(0.25, 0.001, 0.2)
    out = np.zeros(n)
    out[: len(crack)] += crack * 0.5
    out += boom + dust
    return out


def siren(dur=5.0, seed=6) -> np.ndarray:
    n = int(dur * SR)
    t = np.arange(n) / SR
    sweep = 700 + 500 * (0.5 + 0.5 * np.sin(2 * np.pi * (1 / 0.8) * t))
    wave = np.sign(np.sin(2 * np.pi * np.cumsum(sweep) / SR))
    y = _filt_sweep(wave, 3000, 3000) * 0.5
    fade = np.ones(n)
    fade[: int(0.5 * SR)] = np.linspace(0, 1, int(0.5 * SR))
    return y * fade


def ambience(dur=10.0, seed=7) -> np.ndarray:
    n = int(dur * SR)
    t = np.arange(n) / SR
    brown = np.cumsum(noise(dur, seed)) / np.sqrt(n)
    y = _filt_sweep(brown, 300, 300) * 2.2
    lfo = 0.7 + 0.3 * np.sin(2 * np.pi * 0.13 * t + 1.0)
    return y * lfo


def wind(dur=6.0, seed=8) -> np.ndarray:
    y = _filt_sweep(noise(dur, seed), 700, 200)
    n = int(dur * SR)
    e = 0.6 + 0.4 * np.sin(2 * np.pi * 0.2 * np.arange(n) / SR)
    return y * e * 0.5


def heartbeat(dur=5.0, seed=9) -> np.ndarray:
    n = int(dur * SR)
    t = np.arange(n) / SR
    out = np.zeros(n)
    period = 0.9
    for start in np.arange(0.1, dur, period):
        i = int(start * SR)
        if i + int(0.3 * SR) >= n:
            break
        thump = np.sin(2 * np.pi * 55 * t[: int(0.3 * SR)]) * np.exp(-t[: int(0.3 * SR)] * 22)
        out[i: i + int(0.3 * SR)] += thump
        j = i + int(0.28 * SR)
        if j + int(0.3 * SR) < n:
            out[j: j + int(0.3 * SR)] += thump * 0.8
    return out * 0.9


def web_zip(dur=0.4, seed=10) -> np.ndarray:
    n = int(dur * SR)
    t = np.arange(n) / SR
    f = np.linspace(5200, 1800, n)
    chirp = np.sin(2 * np.pi * np.cumsum(f) / SR)
    return (chirp + noise(dur, seed) * 0.25) * _env(dur, 0.01, 0.5) * 0.5


def engine(dur=4.0, seed=11) -> np.ndarray:
    n = int(dur * SR)
    t = np.arange(n) / SR
    f = 55 + 12 * np.sin(2 * np.pi * 1.7 * t)
    saw = 2 * ((f * t) % 1) - 1
    y = _filt_sweep(saw + noise(dur, seed) * 0.3, 600, 600)
    return y * _env(dur, 0.2, 0.5) * 0.7


# ── Music ────────────────────────────────────────────────────────

BPM = 140
BEAT = 60.0 / BPM

CHORDS = {
    "Am": [110.0, 130.81, 164.81, 220.0],
    "F": [87.31, 110.0, 130.81, 174.61],
    "C": [130.81, 164.81, 196.0, 261.63],
    "G": [98.0, 123.47, 146.83, 196.0],
}
ROOTS = {"Am": 55.0, "F": 43.65, "C": 65.41, "G": 49.0}
PROG = ["Am", "F", "C", "G"]


def _note(freq: float, dur: float, amp: float = 0.4, shape="saw") -> np.ndarray:
    n = int(dur * SR)
    t = np.arange(n) / SR
    if shape == "saw":
        wave = 2 * ((freq * t) % 1) - 1
        wave += 0.5 * 2 * ((2 * freq * t) % 1) - 0.5
    elif shape == "sine":
        wave = np.sin(2 * np.pi * freq * t)
        wave += 0.3 * np.sin(4 * np.pi * freq * t)
    else:
        wave = np.sin(2 * np.pi * freq * t)
    y = _lowpass(wave, min(freq * 6, 4000)) * amp
    return y * _env(dur, 0.005, min(dur * 0.5, 0.15))


def _pad(chord: str, dur: float) -> np.ndarray:
    n = int(dur * SR)
    out = np.zeros(n)
    for f in CHORDS[chord]:
        t = np.arange(n) / SR
        out += np.sin(2 * np.pi * f * t)
        out += 0.4 * np.sin(2 * np.pi * f * 2 * t)
        out += 0.25 * np.sin(2 * np.pi * (f * 1.003) * t)
    env = np.ones(n)
    a = int(0.8 * SR)
    e_ = int(0.9 * SR)
    env[:a] = np.linspace(0, 1, a)
    env[-e_:] *= np.linspace(1, 0, e_)
    return _lowpass(out, 1400) * env / 6.0


def _kick(dur=0.30) -> np.ndarray:
    n = int(dur * SR)
    t = np.arange(n) / SR
    return np.sin(2 * np.pi * (140 - 90 * t) * t) * np.exp(-t * 30) * 1.2


def _snare(dur=0.22, seed=12) -> np.ndarray:
    n = int(dur * SR)
    t = np.arange(n) / SR
    tone = np.sin(2 * np.pi * 190 * t) * np.exp(-t * 40)
    return (noise(dur, seed) * np.exp(-t * 45) * 0.8 + tone) * 0.8


def _hat(dur=0.06, seed=13) -> np.ndarray:
    return noise(dur, seed) * _env(dur, 0.001, 0.05) * 0.4


def _riser(dur=3.0, seed=14) -> np.ndarray:
    n = int(dur * SR)
    t = np.arange(n) / SR
    y = _filt_sweep(noise(dur, seed), 300, 8000)
    e = np.linspace(0, 1, n) ** 2
    tone = np.sin(2 * np.pi * np.cumsum(np.linspace(200, 900, n)) / SR)
    return (y * e + tone * e * 0.4) * 0.5


def build_music(total: float, impact_at: float = 76.5, riser2_at: float = 73.5) -> np.ndarray:
    n_total = int(total * SR)
    buf = np.zeros(n_total)

    def add(x: np.ndarray, at: float, gain: float):
        i = int(at * SR)
        if i < 0:
            x = x[-i:]
            i = 0
        end = min(i + len(x), n_total)
        if i < end:
            buf[i:end] += x[: end - i] * gain

    def bar_time(bar: int) -> float:
        return bar * 4 * BEAT

    n_bars = int(np.ceil(total / (4 * BEAT)))
    for bar in range(n_bars):
        t0 = bar_time(bar)
        chord = PROG[bar % 4]
        # pads (whole track, quiet early)
        sec = "intro" if t0 < 6.5 else ("build" if t0 < 19 else ("after" if t0 > 78 else "chase"))
        pad_g = {"intro": 0.9, "build": 0.7, "chase": 0.5, "after": 0.6}[sec]
        add(_pad(chord, 4 * BEAT), t0, pad_g * 0.5)
        # bass eighths
        if t0 >= 6.5 and t0 < 78:
            for e in range(8):
                bt = t0 + e * 0.5 * BEAT
                g = {"build": 0.5, "chase": 0.8, "after": 0.4}[sec]
                add(_note(ROOTS[chord], 0.22 * BEAT, amp=0.5, shape="saw"), bt, g * 0.5)
        # drums
        if t0 >= 19 and t0 < 78:
            for b in range(4):
                bt = t0 + b * BEAT
                add(_kick(), bt, 0.55)
                if b in (1, 3):
                    add(_snare(), bt, 0.5)
                if t0 >= 50:
                    for s in range(2):
                        add(_hat(), bt + s * 0.5 * BEAT, 0.35)
        elif t0 >= 6.5 and t0 < 19:
            for b in range(4):
                add(_kick(), t0 + b * BEAT, 0.18)

    # risers
    add(_riser(3.0), 16.0, 0.6)
    add(_riser(2.5), riser2_at, 0.9)
    # impact
    add(crash(4.0), impact_at, 1.0)
    # final hit
    hit_len = int(0.7 * SR)
    k = np.zeros(hit_len)
    kk = _kick(0.6)
    k[: len(kk)] += kk
    k += _note(220.0, 0.7, 0.5, "saw")
    add(k, 88.3, 0.7)
    add(_pad("Am", 2.0), 88.0, 0.7)
    return buf


# ── Motion / transform engine ────────────────────────────────────

_VIGN = None


def _vignette() -> np.ndarray:
    global _VIGN
    if _VIGN is not None:
        return _VIGN
    yy, xx = np.mgrid[0:H, 0:W].astype(np.float32)
    d = np.sqrt(((xx - W / 2) / (W / 2)) ** 2 + ((yy - H / 2) / (H / 2)) ** 2)
    m = 1 - 0.38 * np.clip((d - 0.45) / 0.55, 0, 1) ** 1.5
    _VIGN = m[..., None]
    return _VIGN


def _motion_state(motion: str, t: float, dur: float, rng: random.Random, flash_events=None):
    p = t / dur
    flash = 0.0
    if flash_events:
        for ft in flash_events:
            d = t - ft
            if 0 <= d < 0.12:
                flash = max(flash, 1 - d / 0.12)
    if motion == "push_in":
        return 1.02 + 0.18 * p, 0.0, -0.05 * p, 0.0, flash, 1.0
    if motion == "calm_in":
        return 1.00 + 0.14 * p, 0.0, 0.0, 0.0, flash, 1.0
    if motion == "dolly_in":
        return 1.02 + 0.20 * p, 0.0, 0.01 * p, 0.0, flash, 1.0
    if motion == "speed_fwd":
        return 1.12 + 0.45 * p, 0.04 * np.sin(5 * np.pi * p), 0.02 * np.sin(4 * np.pi * p), 3.5, flash, 0.92
    if motion == "drift":
        return 1.08, -0.14 + 0.28 * p, 0.03 * np.sin(p * np.pi), 0.0, flash, 1.0
    if motion == "fast_pan":
        return 1.24, -0.3 + 0.6 * p, 0.05 * np.sin(4 * np.pi * p), 1.6, flash, 0.94
    if motion == "descend":
        return 1.55 - 0.4 * p, 0.05 * np.sin(3 * np.pi * p), 0.12 * p, 1.8, flash, 0.94
    if motion == "swing":
        sp = 2.4
        ph = rng.uniform(0, 6.28)
        wob = 2 * np.pi * t / sp
        scale = 1.06 + 0.3 * abs(np.sin(wob + 0.5))
        cx = 0.20 * np.sin(wob + ph)
        cy = 0.16 * np.cos(wob + ph * 0.7)
        vel = abs(np.cos(wob + 0.5)) + 0.3
        blur = 2.0 + 4.5 * vel
        return scale, cx, cy, min(blur, 7.0), flash, 0.9
    if motion == "shake":
        decay = 1 - p
        cx = rng.uniform(-0.035, 0.035) * decay
        cy = rng.uniform(-0.035, 0.035) * decay
        return 1.30, cx, cy, 1.2, flash, 0.88
    if motion == "crash":
        decay = 1 - p
        cx = rng.uniform(-0.08, 0.08) * decay
        cy = rng.uniform(-0.08, 0.08) * decay
        return 1.30 + 0.3 * p, cx, cy, 2.5 * decay + 0.5, flash, 0.55 + 0.45 * p
    return 1.08, 0.0, 0.0, 0.0, flash, 1.0


def _transform(gf, t, motion, dur, rng, flash_events=None, grade=(1.0, 1.0, 1.0)):
    img = Image.fromarray(gf(t))
    W0, H0 = img.size
    r = W / H  # 0.5625 target
    if W0 / H0 > r:
        bw, bh = int(H0 * r), H0
        bx, by = (W0 - bw) // 2, 0
    else:
        bh, bw = int(W0 / r), W0
        bx, by = 0, (H0 - bh) // 2

    scale, cx, cy, blur, flash, dark = _motion_state(motion, t, dur, rng, flash_events)
    w = int(bw / scale)
    h = int(bh / scale)
    cxw = int(bx + bw / 2 + cx * bw)
    cyh = int(by + bh / 2 + cy * bh)
    x0 = max(0, min(W0 - w, cxw - w // 2))
    y0 = max(0, min(H0 - h, cyh - h // 2))
    crop = img.crop((x0, y0, x0 + w, y0 + h)).resize((W, H), Image.LANCZOS)

    if blur > 0.4:
        crop = crop.filter(ImageFilter.GaussianBlur(radius=float(blur)))

    arr = np.asarray(crop, dtype=np.float32)
    arr *= _vignette()
    arr[..., 0] *= grade[0]
    arr[..., 1] *= grade[1]
    arr[..., 2] *= grade[2]
    if dark < 1.0:
        arr *= dark
    if flash > 0:
        arr += (255 - arr) * flash * 0.85
    return np.clip(arr, 0, 255).astype(np.uint8)


# ── Video build ──────────────────────────────────────────────────

def render_scene(name: str, paths: list[Path], dur: float, motion: str,
                 flash_events=None, grade=(1.0, 1.0, 1.0)) -> Path:
    rng = random.Random(name)
    clips = []
    for p in paths:
        base = VideoFileClip(str(p))
        if base.duration < dur:
            base = concatenate_videoclips([base] * int(np.ceil(dur / base.duration))).subclipped(0, dur)
        else:
            start = rng.uniform(0, base.duration - dur)
            base = base.subclipped(start, start + dur)
        clips.append(base)

    if len(clips) == 1:
        src = clips[0]
    else:
        each = dur / len(clips)
        src = concatenate_videoclips([c.subclipped(0, each) for c in clips])

    out = src.transform(lambda gf, t: _transform(gf, t, motion, dur, rng, flash_events, grade))
    out_path = TEMP_DIR / f"spider_scene_{name}.mp4"
    out.write_videofile(str(out_path), codec=VIDEO_CODEC, fps=VIDEO_FPS,
                        pixel_format=VIDEO_PIXFMT, bitrate=VIDEO_BITRATE,
                        preset="medium", ffmpeg_params=["-allow_sw", "1"],
                        logger=None, audio=False)
    src.close()
    return out_path


# ── Audio mix ────────────────────────────────────────────────────

def build_audio(total: float, voice_lines: dict, starts: dict) -> np.ndarray:
    from moviepy import AudioFileClip
    n_total = int(total * SR)
    buf = np.zeros(n_total)

    def add(x: np.ndarray, at: float, gain: float):
        i = int(at * SR)
        if i < 0:
            x = x[-i:]
            i = 0
        end = min(i + len(x), n_total)
        if i < end:
            buf[i:end] += x[: end - i] * gain

    # continuous layers
    add(_norm(ambience(20, seed=20)) * 0.22, 0.0, 1.0)
    add(_norm(wind(8, seed=21)) * 0.30, 0.5, 1.0)
    add(_norm(ambience(15, seed=22)) * 0.18, 72.0, 1.0)
    add(_norm(engine(4, seed=23)) * 0.45, 50.0, 1.0)
    add(_norm(siren(5, seed=24)) * 0.30, 12.5, 1.0)
    add(_norm(siren(4, seed=25)) * 0.35, 52.0, 1.0)
    add(_norm(heartbeat(5, seed=26)) * 0.50, 70.0, 1.0)
    add(_norm(heartbeat(4, seed=27)) * 0.55, 80.0, 1.0)

    # SFX schedule (time, func, gain)
    sfx = [
        (6.9, whoosh(1.2, down=False, seed=31), 0.7),
        (13.0, whoosh(1.0, down=True, seed=32), 0.6),
        (19.3, web_zip(0.4, seed=33), 0.7),
        (19.4, whoosh(1.4, down=True, seed=34), 0.8),
        (24.2, whoosh(2.0, down=True, seed=35), 1.0),
        (27.0, whoosh(1.4, down=False, seed=36), 0.8),
        (30.5, whoosh(1.5, down=True, seed=37), 0.9),
        (34.5, whoosh(1.3, down=False, seed=38), 0.8),
        (38.0, whoosh(1.6, down=True, seed=39), 0.9),
        (42.0, whoosh(1.4, down=False, seed=40), 0.8),
        (46.0, whoosh(1.5, down=True, seed=41), 0.9),
        (50.5, whoosh(1.2, down=True, seed=42), 0.8),
        (55.0, brake(1.2, seed=43), 0.6),
        (57.0, whoosh(1.3, down=True, seed=44), 0.8),
        (60.0, metal_rip(1.6, seed=45), 0.9),
        (60.2, punch(0.25, seed=46), 0.9),
        (60.5, whoosh(1.0, down=False, seed=47), 0.6),
        (64.0, punch(0.25, seed=48), 0.9),
        (65.0, punch(0.25, seed=49), 0.9),
        (66.5, punch(0.25, seed=50), 1.0),
        (67.2, punch(0.25, seed=51), 0.9),
        (69.8, punch(0.3, seed=52), 1.0),
        (70.5, brake(1.0, seed=53), 0.5),
        (72.5, engine(3, seed=54), 0.6),
        (74.5, whoosh(1.2, down=True, seed=55), 0.8),
        (76.3, brake(0.8, seed=56), 0.7),
        (86.0, web_zip(0.4, seed=57), 0.6),
        (86.3, whoosh(1.0, down=False, seed=58), 0.5),
        (88.0, whoosh(1.4, down=True, seed=59), 0.6),
    ]
    for at, x, g in sfx:
        add(_norm(x) * g, at, 1.0)

    # narration + shouts
    for (at, text), (path, d) in voice_lines.items():
        clip = AudioFileClip(str(path))
        arr = clip.to_soundarray(fps=SR)[:, 0] if clip.nchannels == 1 else clip.to_soundarray(fps=SR).mean(axis=1)
        add(_norm(np.asarray(arr, dtype=np.float64)), at, 1.0)
        clip.close()

    # music
    add(_norm(build_music(total)) * 0.5, 0.0, 1.0)
    return buf


def write_wav(x: np.ndarray, path: Path):
    x = np.tanh(x * 0.8) / np.tanh(0.8)  # soft-knee saturation on hot peaks
    peak = np.max(np.abs(x))
    if peak > 1e-9:
        x = x / peak * 0.89
    x = np.clip(x, -1, 1)
    with wave.open(str(path), "w") as wf:
        wf.setnchannels(2)
        wf.setsampwidth(2)
        wf.setframerate(SR)
        inter = np.column_stack([x, x])
        wf.writeframes((inter * 32767).astype(np.int16).tobytes())


# ── Main ─────────────────────────────────────────────────────────

def main():
    random.seed(7)
    print("  Spider-Man cinematic chase — 9:16 vertical, ~91s\n")

    total = sum(s[1] for s in SCENES)
    print(f"  Total duration: {total:.1f}s across {len(SCENES)} scenes")

    print("  Generating voice lines (Edge-TTS)...")
    voice_lines = make_voice_lines()

    print("  Fetching stock footage...")
    scene_clips = {}
    for scene in SCENES:
        name, dur, motion, clips, queries = scene
        paths = fetch_scene_clips(scene, TEMP_DIR)
        print(f"    {name:12s} -> {len(paths)} clip(s)")
        scene_clips[name] = paths

    print("  Rendering scenes...")
    scene_paths = []
    flash_map = {
        "mask_on": [0.0, 0.1, 0.25],
        "rip_door": [0.0, 0.1, 0.2, 0.35],
        "fight": [1.8, 2.8, 3.8, 5.2],
        "crash": [0.0, 0.08],
    }
    grade_map = {
        "mask_on": (1.15, 0.75, 0.75),
        "fight": (1.1, 0.85, 0.8),
        "crash": (0.9, 0.95, 1.05),
    }
    for scene in SCENES:
        name, dur, motion, clips, queries = scene
        paths = scene_clips[name]
        if not paths:
            print(f"    ! {name}: no stock found, using gradient fallback")
            paths = [_make_gradient(dur)]
        out = render_scene(name, paths, dur, motion,
                           flash_events=flash_map.get(name),
                           grade=grade_map.get(name, (1.0, 1.0, 1.0)))
        scene_paths.append(out)
        print(f"    {name:12s} rendered")

    print("  Concatenating scenes (ffmpeg)...")
    listfile = TEMP_DIR / "spider_concat.txt"
    listfile.write_text("".join(f"file '{p.resolve()}'\n" for p in scene_paths))
    concat = TEMP_DIR / "spider_visual.mp4"
    subprocess.run(["ffmpeg", "-y", "-f", "concat", "-safe", "0", "-i", str(listfile),
                    "-c", "copy", str(concat)], check=True, capture_output=True)

    print("  Building audio mix (SFX + music + voice)...")
    audio = build_audio(total, voice_lines, {})
    wav = TEMP_DIR / "spider_audio.wav"
    write_wav(audio, wav)

    print("  Muxing final video...")
    out = OUTPUT_DIR / "spiderman_chase.mp4"
    subprocess.run(["ffmpeg", "-y", "-i", str(concat), "-i", str(wav),
                    "-c:v", "copy", "-c:a", "aac", "-b:a", "192k",
                    "-movflags", "+faststart", str(out)], check=True, capture_output=True)

    print(f"\n  ✅ Done: {out}")
    print(f"  Duration: {total:.1f}s  Size: {out.stat().st_size / 1e6:.1f} MB")


def _make_gradient(dur: float) -> Path:
    import numpy as np
    frames = []
    for i in range(int(dur * VIDEO_FPS)):
        p = i / int(dur * VIDEO_FPS)
        top = np.array([20, 10, 40], dtype=np.uint8)
        bot = np.array([60 + int(120 * p), 30, 20], dtype=np.uint8)
        yy = np.linspace(0, 1, H)[:, None, None]
        frame = (top[None, None, :] * (1 - yy) + bot[None, None, :] * yy).astype(np.uint8)
        frames.append(np.repeat(frame, W, axis=1))
    from moviepy import ImageSequenceClip
    seq = ImageSequenceClip(frames, fps=VIDEO_FPS)
    out_path = TEMP_DIR / "spider_fallback.mp4"
    seq.write_videofile(str(out_path), codec=VIDEO_CODEC, fps=VIDEO_FPS,
                        pixel_format=VIDEO_PIXFMT, bitrate=VIDEO_BITRATE,
                        logger=None, audio=False)
    return out_path


if __name__ == "__main__":
    main()
