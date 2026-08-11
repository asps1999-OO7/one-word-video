#!/usr/bin/env python3
"""
Spider-Man comic-book read-through.

Static FLUX panels + comic speech/thought bubbles + per-character Edge-TTS
voices + onomatopoeia, laid over the same SFX/music drama as the film cut.
No motion, no stock footage.

    python spiderman_comic.py
"""

import asyncio
import random
import subprocess
from pathlib import Path

import numpy as np
from PIL import Image, ImageDraw, ImageFont

from moviepy import VideoClip

import spiderman_chase as sc
from config import TEMP_DIR, OUTPUT_DIR, VIDEO_CODEC, VIDEO_FPS, VIDEO_PIXFMT, VIDEO_BITRATE

W, H = 1080, 1920
STORY = TEMP_DIR / "story"
FONT_COMIC = "/System/Library/Fonts/Supplemental/Comic Sans MS Bold.ttf"
FONT_ONO = "/System/Library/Fonts/Supplemental/Impact.ttf"
FONT_TITLE = "/System/Library/Fonts/Supplemental/Arial Bold.ttf"

INK = (0, 0, 0, 255)
PAPER = (255, 255, 255, 255)
YELLOW = (255, 238, 140, 240)
FADE = 0.35

# ── Scenes: name, keyframe, dur, title, grade ────────────────────
SCENES = [
    dict(name="esb_wide",    src="01_esb_wide",     dur=8.0, title="MANHATTAN  /  6:47 PM", grade=(1.0, 1.0, 1.0)),
    dict(name="rooftop",     src="02_rooftop",      dur=7.0, title=None, grade=(1.0, 1.0, 1.0)),
    dict(name="van_getaway", src="03_van_getaway",  dur=7.0, title="ARMORED VAN  /  STREET LEVEL", grade=(1.0, 1.0, 1.0)),
    dict(name="mask",        src="04_mask",         dur=5.0, title=None, grade=(1.10, 0.85, 0.85)),
    dict(name="leap",        src="05_leap",         dur=5.0, title=None, grade=(1.0, 1.0, 1.0)),
    dict(name="swing_pov",   src="06_swing_pov",    dur=8.0, title=None, grade=(1.0, 1.0, 1.0)),
    dict(name="swing_arc",   src="07_swing_arc",    dur=7.0, title=None, grade=(1.0, 1.0, 1.0)),
    dict(name="swing_low",   src="08_swing_low",    dur=8.0, title=None, grade=(1.0, 1.0, 1.0)),
    dict(name="van_roof",    src="09_van_roof",     dur=8.0, title=None, grade=(1.0, 1.0, 1.0)),
    dict(name="door_rip",    src="10_door_rip",     dur=6.0, title=None, grade=(1.05, 0.95, 0.90)),
    dict(name="fight",       src="11_fight_inside", dur=7.0, title=None, grade=(1.15, 0.85, 0.80)),
    dict(name="steer",       src="12_steer_site",   dur=6.0, title="CONSTRUCTION SITE  /  42ND ST", grade=(1.0, 0.95, 0.92)),
    dict(name="crash",       src="13_crash",        dur=6.0, title=None, grade=(0.95, 0.97, 1.03)),
    dict(name="landing",     src="14_landing",      dur=8.0, title="JUST ANOTHER DAY", grade=(1.05, 1.0, 0.95)),
]

# ── Voices per character ──────────────────────────────────────────
VOICES = {
    "narrator":      (["en-US-AndrewNeural", "en-US-JasonNeural", sc.DEEP_VOICE], "-10Hz", "-5%"),
    "spider_thought": ([sc.DEEP_VOICE], "-25Hz", "-5%"),
    "spider_speak":  ([sc.DEEP_VOICE], "+5Hz", "+15%"),
    "driver":        ([sc.DRIVER_VOICE], "+12Hz", "+20%"),
    "police":        ([sc.POLICE_VOICE], "+0Hz", "+30%"),
}

# scene-relative times
DIALOGUE = [
    # ── ACT ONE: THE QUIET CITY ──────────────────────────────────
    ("esb_wide",    0.8, 6.8, "narrator", "IT'S THE QUIET HOURS THE CITY LIES ABOUT."),
    ("esb_wide",    2.5, 6.8, "spider_thought", "C'MON... ONE BORING NIGHT. PLEASE."),
    ("rooftop",     0.8, 6.5, "spider_thought", "ME AND MY BIG MOUTH."),
    ("van_getaway", 0.5, 6.5, "narrator", "AN ARMORED VAN. THE PAYROLL TAKES A WALK."),
    ("van_getaway", 2.5, 6.5, "spider_thought", "AH. SO IT'S THAT KIND OF NIGHT."),
    # ── ACT TWO: THE CHASE ───────────────────────────────────────
    ("mask",        0.3, 4.5, "spider_thought", "LUCKY ME."),
    ("leap",        0.3, 4.5, "narrator", "SOME PEOPLE FALL."),
    ("leap",        1.5, 4.5, "spider_thought", "HERE GOES NOTHING!"),
    ("swing_pov",   0.5, 7.0, "narrator", "TWO HUNDRED FEET OF NOTHING, COMING UP."),
    ("swing_pov",   2.5, 6.5, "spider_speak", "WOOO-HOOO!"),
    ("swing_arc",   1.0, 6.5, "spider_thought", "BET YOU'VE NEVER SEEN THE SKYLINE LIKE THIS."),
    ("swing_low",   0.5, 7.0, "narrator", "THE VAN DOESN'T TURN. I DO."),
    ("van_roof",    1.0, 7.0, "police", "FREEZE! STOP! THIS IS THE POLICE!"),
    ("van_roof",    3.2, 7.0, "spider_speak", "KEEP UP, OFFICERS! THE VAN'S GOT THE MONEY!"),
    ("door_rip",    1.2, 5.5, "spider_thought", "OPEN UP, FELLAS."),
    ("door_rip",    2.5, 5.5, "spider_speak", "PARTY'S OVER."),
    ("door_rip",    3.4, 5.5, "driver", "WHO'S ON THE—?!"),
    ("fight",       1.5, 6.5, "driver", "GET HIM OFF ME! GET HIM OFF—"),
    ("fight",       3.0, 6.5, "spider_thought", "ROAD RAGE. MY FAVORITE."),
    ("fight",       4.2, 6.5, "spider_speak", "NIGHT-NIGHT."),
    # ── ACT THREE: THE LANDING ───────────────────────────────────
    ("steer",       1.0, 5.5, "narrator", "SOMETIMES THE HERO DOESN'T STOP THE CAR."),
    ("steer",       3.0, 5.5, "spider_thought", "ROAD TRIP'S OVER."),
    ("crash",       0.5, 5.5, "narrator", "HE GIVES THEM A SOFT LANDING."),
    ("crash",       1.5, 5.5, "police", "SUSPECTS DOWN! SUSPECTS DOWN!"),
    ("crash",       3.2, 5.5, "spider_thought", "SOFT-ISH."),
    ("landing",     1.0, 7.0, "narrator", "AND THAT'S HOW YOU LAND A THURSDAY."),
    ("landing",     4.5, 7.0, "spider_thought", "BORING NIGHTS ARE OVERRATED."),
    ("landing",     6.2, 7.0, "narrator", "JUST ANOTHER DAY IN THE CITY THAT NEVER SLEEPS."),
]

# scene-relative onomatopoeia timed to the SFX
ONO = [
    ("esb_wide",    7.3, 9.0, "WHOOSH", (255, 255, 255), -6),
    ("van_getaway", 0.0, 1.8, "WHOOSH", (255, 255, 255), 6),
    ("mask",        0.6, 2.4, "THWIP!", (180, 230, 255), -8),
    ("leap",        0.8, 2.4, "WHOOSH", (255, 255, 255), -5),
    ("swing_pov",   0.8, 2.4, "WHOOSH", (255, 255, 255), 5),
    ("swing_arc",   0.3, 2.0, "SWING!", (160, 235, 255), -6),
    ("swing_low",   0.3, 2.0, "SWING!", (160, 235, 255), 6),
    ("van_roof",    3.3, 5.0, "SCREECH!", (255, 180, 80), -4),
    ("door_rip",    0.3, 2.5, "SHHRIP!", (255, 90, 70), -10),
    ("fight",       0.6, 1.9, "POW!", (255, 220, 60), -8),
    ("fight",       2.2, 3.5, "BAM!", (255, 220, 60), 8),
    ("fight",       4.2, 5.5, "WHAM!", (255, 220, 60), -6),
    ("crash",       0.3, 3.0, "CRAAASH!", (255, 90, 70), -5),
    ("landing",     0.4, 1.8, "THWIP!", (180, 230, 255), -8),
]


# ── Text / draw helpers ───────────────────────────────────────────

_DUMMY = Image.new("RGBA", (8, 8))
_DRAW = ImageDraw.Draw(_DUMMY)


def _font(size: int, path: str = FONT_COMIC):
    try:
        return ImageFont.truetype(path, size)
    except Exception:
        return ImageFont.load_default()


def _text_w(text: str, font) -> int:
    bbox = _DRAW.textbbox((0, 0), text, font=font)
    return bbox[2] - bbox[0]


def _text_h(font) -> int:
    asc, desc = font.getmetrics()
    return asc + desc


def _wrap_lines(text: str, font, max_w: int) -> list[str]:
    words = text.split()
    lines, cur = [], ""
    for w in words:
        t = (cur + " " + w).strip()
        if _text_w(t, font) <= max_w:
            cur = t
        else:
            if cur:
                lines.append(cur)
            cur = w
    if cur:
        lines.append(cur)
    return lines


def _text_block(lines, font) -> tuple[int, int, int]:
    lh = _text_h(font) + 6
    tw = max(_text_w(l, font) for l in lines)
    return tw, lh, lh * len(lines)


def _draw_centered(d, cx, cy, line, font):
    bbox = d.textbbox((0, 0), line, font=font)
    x = cx - (bbox[2] - bbox[0]) / 2
    y = cy - (bbox[3] - bbox[1]) / 2 - bbox[1]
    d.text((x, y), line, font=font, fill=(20, 20, 20, 255))


def _canvas():
    return Image.new("RGBA", (W, H), (0, 0, 0, 0))


def _draw_tail(d, pts):
    d.polygon(pts, fill=INK)
    ax, ay = pts[-1]
    inner = []
    for x, y in pts[:-1]:
        vx, vy = ax - x, ay - y
        L = max(np.hypot(vx, vy), 1e-6)
        inner.append((x + vx / L * 8, y + vy / L * 8))
    inner.append((ax, ay))
    d.polygon(inner, fill=PAPER)


def _draw_cloud_body(d, x0, y0, x1, y1, ring=7):
    R = 32
    n = max(3, int((x1 - x0) / (R * 1.8)))
    xs = np.linspace(x0, x1, n)
    centers = ([(c, y0) for c in xs] + [(c, y1) for c in xs]
               + [(x0, (y0 + y1) / 2), (x1, (y0 + y1) / 2)])
    for cx, cy in centers:
        d.ellipse([cx - R, cy - R, cx + R, cy + R], fill=INK)
    for cx, cy in centers:
        d.ellipse([cx - R + ring, cy - R + ring, cx + R - ring, cy + R - ring], fill=PAPER)
    d.rounded_rectangle([x0, y0, x1, y1], radius=20, fill=PAPER)


def _draw_puffs(d, x0, y1):
    for px, py, pr in [(x0 - 6, y1 + 22, 26), (x0 - 24, y1 + 50, 18), (x0 - 32, y1 + 74, 11)]:
        d.ellipse([px - pr, py - pr, px + pr, py + pr], fill=INK)
        d.ellipse([px - pr + 7, py - pr + 7, px + pr - 7, py + pr - 7], fill=PAPER)


# ── Overlay renderers (full-frame RGBA canvases) ──────────────────

def render_narration(text: str):
    font = _font(50, FONT_COMIC)
    lines = _wrap_lines(text, font, 860)
    tw, lh, th = _text_block(lines, font)
    pad = 40
    w, h = tw + 2 * pad, th + 2 * pad
    x0, y0 = (W - w) // 2, 150
    c = _canvas()
    d = ImageDraw.Draw(c)
    d.rounded_rectangle([x0, y0, x0 + w, y0 + h], radius=22, fill=YELLOW, outline=INK, width=6)
    y = y0 + pad + lh / 2
    for ln in lines:
        _draw_centered(d, W / 2, y, ln, font)
        y += lh
    return c


def render_cloud(text: str):
    font = _font(52, FONT_COMIC)
    lines = _wrap_lines(text, font, 720)
    tw, lh, th = _text_block(lines, font)
    pad_x, pad_y = 52, 42
    w, h = tw + 2 * pad_x, th + 2 * pad_y
    x1, x0 = W - 44, W - 44 - w
    y0, y1 = 400, 400 + h
    c = _canvas()
    d = ImageDraw.Draw(c)
    _draw_cloud_body(d, x0, y0, x1, y1)
    _draw_puffs(d, x0, y1)
    y = y0 + pad_y + lh / 2
    for ln in lines:
        _draw_centered(d, (x0 + x1) / 2, y, ln, font)
        y += lh
    return c


def render_speech(text: str, anchor: str):
    font = _font(52, FONT_COMIC)
    lines = _wrap_lines(text, font, 760)
    tw, lh, th = _text_block(lines, font)
    pad_x, pad_y = 46, 40
    w, h = tw + 2 * pad_x, th + 2 * pad_y
    if anchor == "bl":
        x0, x1 = 44, 44 + w
        y1, y0 = H - 170, H - 170 - h
        tail = [(x0 + 40, y1), (x0 + 150, y1), (90, H - 60)]
    elif anchor == "br":
        x1, x0 = W - 44, W - 44 - w
        y1, y0 = H - 170, H - 170 - h
        tail = [(x1 - 150, y1), (x1 - 40, y1), (W - 90, H - 60)]
    else:  # tr — police, offscreen voice
        x1, x0 = W - 44, W - 44 - w
        y0, y1 = 680, 680 + h
        tail = [(x1 - 150, y0), (x1 - 40, y0), (W - 30, 560)]
    c = _canvas()
    d = ImageDraw.Draw(c)
    d.rounded_rectangle([x0, y0, x1, y1], radius=34, fill=PAPER, outline=INK, width=7)
    _draw_tail(d, tail)
    y = y0 + pad_y + lh / 2
    for ln in lines:
        _draw_centered(d, (x0 + x1) / 2, y, ln, font)
        y += lh
    return c


def render_ono(text: str, color, rot: float):
    size = 190 if len(text) > 6 else 250
    font = _font(size, FONT_ONO)
    tw, th = _text_w(text, font), _text_h(font)
    pad = 130
    img = Image.new("RGBA", (tw + pad, th + pad), (0, 0, 0, 0))
    d = ImageDraw.Draw(img)
    ox, oy = pad // 2, pad // 2
    d.text((ox + 10, oy + 12), text, font=font, fill=(0, 0, 0, 200),
           stroke_width=16, stroke_fill=(0, 0, 0, 255))
    d.text((ox, oy), text, font=font, fill=color + (255,),
           stroke_width=16, stroke_fill=(0, 0, 0, 255))
    img = img.rotate(rot, expand=True, resample=Image.BICUBIC, fillcolor=(0, 0, 0, 0))
    c = _canvas()
    c.alpha_composite(img, ((W - img.width) // 2, int((H - img.height) * 0.52)))
    return c


def render_title(text: str):
    font = _font(40, FONT_TITLE)
    tw, th = _text_w(text, font), _text_h(font)
    c = _canvas()
    d = ImageDraw.Draw(c)
    x0, y0 = (W - tw) // 2 - 40, H - 250
    d.rounded_rectangle([x0, y0, x0 + tw + 80, y0 + th + 46], radius=12, fill=(0, 0, 0, 150))
    d.text((x0 + 40 + 2, y0 + 23 + 2), text, font=font, fill=(0, 0, 0, 220))
    d.text((x0 + 40, y0 + 23), text, font=font, fill=(255, 255, 255, 255))
    return c


def overlay_for(key) -> Image.Image:
    kind = key[0]
    if kind == "na":
        return render_narration(key[1])
    if kind == "th":
        return render_cloud(key[1])
    if kind == "sp":
        return render_speech(key[1], key[2])
    if kind == "ono":
        return render_ono(key[1], key[2], key[3])
    if kind == "title":
        return render_title(key[1])
    raise ValueError(key)


def speaker_key(speaker, text):
    if speaker == "narrator":
        return ("na", text)
    if speaker == "spider_thought":
        return ("th", text)
    if speaker in ("spider_speak",):
        return ("sp", text, "br")
    if speaker == "driver":
        return ("sp", text, "bl")
    if speaker == "police":
        return ("sp", text, "tr")
    raise ValueError(speaker)


# ── Scenes → clips ────────────────────────────────────────────────

def _cover(img: Image.Image) -> Image.Image:
    iw, ih = img.size
    tr = W / H
    if iw / ih > tr:
        nw = int(ih * tr)
        x = (iw - nw) // 2
        img = img.crop((x, 0, x + nw, ih))
    else:
        nh = int(iw / tr)
        y = (ih - nh) // 2
        img = img.crop((0, y, iw, y + nh))
    return img.resize((W, H), Image.LANCZOS)


def render_scene(scene, scene_start: float, ovl_cache: dict) -> Path:
    name = scene["name"]
    pil = _cover(Image.open(STORY / f"{scene['src']}.png").convert("RGB"))
    arr = np.asarray(pil, dtype=np.float32)
    arr *= sc._vignette()
    for i, g in enumerate(scene["grade"]):
        arr[..., i] *= g
    rng = np.random.default_rng(sum(ord(c) for c in name))
    arr += rng.standard_normal((H, W, 1)).astype(np.float32) * 5.0
    base = np.clip(arr, 0, 255).astype(np.uint8)

    dur = scene["dur"]
    overlays = []
    if scene.get("title"):
        overlays.append((0.0, dur, "title", scene["title"]))
    for scn, s, e, speaker, text in DIALOGUE:
        if scn == name:
            overlays.append((s, e, *speaker_key(speaker, text)))
    for scn, s, e, text, color, rot in ONO:
        if scn == name:
            overlays.append((s, e, "ono", text, color, rot))

    numpy_ovs = []
    for s, e, *key in overlays:
        cache_key = tuple(key)
        if cache_key not in ovl_cache:
            ovl_cache[cache_key] = overlay_for(cache_key)
        ov = np.asarray(ovl_cache[cache_key], dtype=np.float32)
        numpy_ovs.append((s, e, ov[..., :3] / 255.0, ov[..., 3:4] / 255.0))

    def make_frame(t):
        f = base.astype(np.float32)
        for s, e, rgb, a in numpy_ovs:
            if s <= t <= e:
                al = min(1.0, (t - s) / FADE, (e - t) / FADE)
                if al > 0:
                    f = f * (1 - a * al) + rgb * a * al * 255.0
        return np.clip(f, 0, 255).astype(np.uint8)

    clip = VideoClip(make_frame, duration=dur).with_fps(VIDEO_FPS)
    out = TEMP_DIR / f"comic_scene_{name}.mp4"
    clip.write_videofile(str(out), codec=VIDEO_CODEC, fps=VIDEO_FPS,
                         pixel_format=VIDEO_PIXFMT, bitrate=VIDEO_BITRATE,
                         preset="medium", ffmpeg_params=["-allow_sw", "1"],
                         logger=None, audio=False)
    return out


# ── Voices ────────────────────────────────────────────────────────

def _voice_key(speaker: str, text: str) -> str:
    return f"{speaker}|{text[:24]}".replace(" ", "_").replace("?", "").replace("!", "").replace("'", "")


def gen_voice(speaker: str, text: str) -> Path:
    candidates, pitch, rate = VOICES[speaker]
    out = TEMP_DIR / f"comic_vo_{_voice_key(speaker, text)}.mp3"
    if out.exists() and out.stat().st_size > 1024:
        return out
    last = None
    for voice in candidates:
        try:
            asyncio.run(sc._tts(text, out, voice, pitch, rate))
            if out.exists() and out.stat().st_size > 1024:
                print(f"    voice [{voice}] -> {text[:38]}")
                return out
        except Exception as e:
            last = e
    raise RuntimeError(f"TTS failed for {speaker}: {last}")


# ── Audio (same drama as the film) ────────────────────────────────

def build_audio(total: float, voice_slots: list) -> np.ndarray:
    from moviepy import AudioFileClip
    n_total = int(total * sc.SR)
    buf = np.zeros(n_total)

    def add(x, at, gain):
        i = int(at * sc.SR)
        if i < 0:
            x = x[-i:]
            i = 0
        end = min(i + len(x), n_total)
        if i < end:
            buf[i:end] += x[: end - i] * gain

    add(sc._norm(sc.ambience(22, seed=40)) * 0.22, 0.0, 1.0)
    add(sc._norm(sc.wind(8, seed=41)) * 0.30, 0.5, 1.0)
    add(sc._norm(sc.ambience(20, seed=42)) * 0.16, 74.0, 1.0)
    add(sc._norm(sc.siren(5, seed=43)) * 0.30, 16.0, 1.0)
    add(sc._norm(sc.siren(4, seed=44)) * 0.35, 56.0, 1.0)
    add(sc._norm(sc.engine(4, seed=45)) * 0.45, 55.0, 1.0)
    add(sc._norm(sc.engine(3, seed=46)) * 0.5, 76.5, 1.0)
    add(sc._norm(sc.heartbeat(5, seed=47)) * 0.5, 64.0, 1.0)

    sfx = [
        (7.5, sc.whoosh(1.3, down=False, seed=50), 0.7),
        (15.0, sc.whoosh(1.1, down=True, seed=51), 0.6),
        (22.9, sc.web_zip(0.4, seed=52), 0.8),
        (23.0, sc.whoosh(1.4, down=True, seed=53), 0.8),
        (28.0, sc.whoosh(2.0, down=True, seed=54), 1.0),
        (33.0, sc.whoosh(1.5, down=False, seed=55), 0.85),
        (36.0, sc.whoosh(1.4, down=True, seed=56), 0.85),
        (39.0, sc.whoosh(1.5, down=False, seed=57), 0.85),
        (42.0, sc.whoosh(1.4, down=True, seed=58), 0.8),
        (45.0, sc.whoosh(1.5, down=False, seed=59), 0.8),
        (48.0, sc.whoosh(1.4, down=True, seed=60), 0.9),
        (51.0, sc.whoosh(1.5, down=False, seed=61), 0.9),
        (54.0, sc.whoosh(1.3, down=True, seed=62), 0.85),
        (58.5, sc.brake(1.2, seed=63), 0.6),
        (63.5, sc.metal_rip(1.6, seed=64), 1.0),
        (63.7, sc.punch(0.25, seed=65), 0.9),
        (64.2, sc.whoosh(1.0, down=False, seed=66), 0.6),
        (69.8, sc.punch(0.25, seed=67), 1.0),
        (70.6, sc.punch(0.25, seed=68), 1.0),
        (71.4, sc.punch(0.3, seed=69), 1.0),
        (72.4, sc.punch(0.25, seed=70), 0.9),
        (73.4, sc.punch(0.3, seed=71), 1.0),
        (76.4, sc.brake(0.9, seed=72), 0.8),
        (82.5, sc.crash(4.0, seed=73), 1.1),
        (88.6, sc.web_zip(0.4, seed=74), 0.7),
        (88.8, sc.whoosh(1.0, down=False, seed=75), 0.6),
    ]
    for at, x, g in sfx:
        add(sc._norm(x) * g, at, 1.0)

    for at, path in voice_slots:
        clip = AudioFileClip(str(path))
        arr = clip.to_soundarray(fps=sc.SR).mean(axis=1)
        add(sc._norm(np.asarray(arr, dtype=np.float64)) * 1.05, at, 1.0)
        clip.close()

    add(sc._norm(sc.build_music(total, impact_at=82.5, riser2_at=79.5)) * 0.5, 0.0, 1.0)
    return buf


# ── Main ──────────────────────────────────────────────────────────

def main():
    starts, t = {}, 0.0
    for s in SCENES:
        starts[s["name"]] = t
        t += s["dur"]
    total = t
    print(f"  Spider-Man COMIC — {total:.0f}s across {len(SCENES)} panels\n")

    print("  Generating character voices (Edge-TTS)...")
    voice_slots = []
    done = set()
    for scn, s, e, speaker, text in DIALOGUE:
        key = (speaker, text)
        if key not in done:
            gen_voice(speaker, text)
            done.add(key)
        at = starts[scn] + s
        voice_slots.append((at, TEMP_DIR / f"comic_vo_{_voice_key(speaker, text)}.mp3"))

    print("  Rendering panels (static)...")
    ovl_cache = {}
    paths = []
    for scene in SCENES:
        out = render_scene(scene, starts[scene["name"]], ovl_cache)
        paths.append(out)
        print(f"    {scene['name']:12s} rendered")

    print("  Cutting panels (hard cuts)...")
    listfile = TEMP_DIR / "comic_concat.txt"
    listfile.write_text("".join(f"file '{p.resolve()}'\n" for p in paths))
    visual = TEMP_DIR / "comic_visual.mp4"
    subprocess.run(["ffmpeg", "-y", "-f", "concat", "-safe", "0", "-i", str(listfile),
                    "-c", "copy", str(visual)], check=True, capture_output=True)

    print("  Building audio...")
    audio = build_audio(total, voice_slots)
    wav = TEMP_DIR / "comic_audio.wav"
    sc.write_wav(audio, wav)

    print("  Muxing final...")
    out = OUTPUT_DIR / "spiderman_comic.mp4"
    subprocess.run(["ffmpeg", "-y", "-i", str(visual), "-i", str(wav),
                    "-c:v", "copy", "-c:a", "aac", "-b:a", "192k",
                    "-af", "loudnorm=I=-14:TP=-1.5:LRA=11",
                    "-movflags", "+faststart", str(out)], check=True, capture_output=True)
    print(f"\n  ✅ Done: {out} ({out.stat().st_size / 1e6:.1f} MB, {total:.0f}s)")


if __name__ == "__main__":
    main()
