#!/usr/bin/env python3
"""
Spider-Man-style cinematic chase — FILM CUT.
FLUX-generated spider-hero keyframes (real character) animated with slow
cinematic camera moves, blended with real stock video for the moving world,
plus full narration / SFX / chase score and title cards.

    python spiderman_film.py

Requires keyframes in temp/story/ (generate with flux_storyboard.py).
"""

import random
import subprocess
from pathlib import Path

import numpy as np
from PIL import Image, ImageDraw, ImageFont

from moviepy import VideoClip, VideoFileClip, concatenate_videoclips

import spiderman_chase as sc
from config import TEMP_DIR, OUTPUT_DIR, VIDEO_CODEC, VIDEO_FPS, VIDEO_PIXFMT, VIDEO_BITRATE

W, H = 1080, 1920
STORY = TEMP_DIR / "story"
FONT = "/System/Library/Fonts/Supplemental/Arial Bold.ttf"

# name, kind(hero|stock), source, dur, move, grade, title
SCENES = [
    dict(name="esb_wide",    kind="hero",  src="01_esb_wide",    dur=8.0, move="calm_in",  grade=(1.0, 1.0, 1.0), title="MANHATTAN  /  6:47 PM"),
    dict(name="rooftop",     kind="hero",  src="02_rooftop",     dur=7.0, move="dolly_in",  grade=(1.0, 1.0, 1.0), title=None),
    dict(name="van_getaway", kind="stock", src="van_getaway",    dur=7.0, move="fast_pan",  grade=(0.95, 1.0, 1.05), title="ARMORED VAN  /  STREET LEVEL"),
    dict(name="mask",        kind="hero",  src="04_mask",        dur=5.0, move="dolly_in",  grade=(1.15, 0.8, 0.8), title=None),
    dict(name="leap",        kind="hero",  src="05_leap",        dur=5.0, move="descend",   grade=(1.0, 1.0, 1.0), title=None),
    dict(name="swing_pov",   kind="stock", src="swing_pov",      dur=8.0, move="speed_fwd", grade=(1.0, 1.0, 1.0), title="THE CHASE"),
    dict(name="swing_arc",   kind="hero",  src="07_swing_arc",   dur=7.0, move="swing",     grade=(1.0, 1.0, 1.0), title=None),
    dict(name="swing_low",   kind="stock", src="swing_low",      dur=8.0, move="speed_fwd", grade=(1.0, 1.0, 1.0), title=None),
    dict(name="van_roof",    kind="hero",  src="09_van_roof",    dur=8.0, move="dolly_in",  grade=(1.0, 1.0, 1.0), title=None),
    dict(name="door_rip",    kind="hero",  src="10_door_rip",    dur=6.0, move="shake",     grade=(1.05, 0.95, 0.9), title=None),
    dict(name="fight",       kind="hero",  src="11_fight_inside", dur=7.0, move="shake",    grade=(1.15, 0.8, 0.75), title=None),
    dict(name="steer",       kind="hero",  src="12_steer_site",  dur=6.0, move="fast_pan",  grade=(1.0, 0.95, 0.9), title="CONSTRUCTION SITE  /  42ND ST"),
    dict(name="crash",       kind="stock", src="crash",          dur=6.0, move="crash",     grade=(0.9, 0.95, 1.05), title=None),
    dict(name="landing",     kind="hero",  src="14_landing",     dur=8.0, move="calm_in",   grade=(1.05, 1.0, 0.95), title="JUST ANOTHER DAY"),
]

VO_LINES = [
    (0.5, "From the tallest tower in the city, a guardian watches."),
    (16.0, "An armored van. Robbers, on the run."),
    (23.0, "Time to work."),
    (28.0, "He throws himself off the ledge."),
    (33.0, "And becomes the wind itself."),
    (55.5, "Street after street. He closes in."),
    (63.5, "One kick. The back door rips clean off."),
    (69.5, "The driver never sees him coming."),
    (76.5, "He steers them into a mountain of sand."),
    (82.5, "And slips out, just before impact."),
    (89.0, "Just another day, in the city that never sleeps."),
]
SHOUT_LINES = [
    (56.5, "Freeze! Stop! This is the police!", sc.POLICE_VOICE, "+0Hz", "+30%"),
    (70.5, "What the...? No! No! No!", sc.DRIVER_VOICE, "+12Hz", "+20%"),
    (83.5, "Suspects down! Suspects down!", sc.POLICE_VOICE, "+0Hz", "+30%"),
]

FLASH_MAP = {
    "mask": [0.0, 0.1],
    "door_rip": [0.0, 0.12, 0.24],
    "fight": [1.6, 2.6, 3.6, 5.2],
    "crash": [0.0, 0.08],
}

_VIGN = None
_GRN = None


def _vignette():
    global _VIGN
    if _VIGN is not None:
        return _VIGN
    yy, xx = np.mgrid[0:H, 0:W].astype(np.float32)
    d = np.sqrt(((xx - W / 2) / (W / 2)) ** 2 + ((yy - H / 2) / (H / 2)) ** 2)
    _VIGN = (1 - 0.42 * np.clip((d - 0.4) / 0.6, 0, 1) ** 1.5)[..., None]
    return _VIGN


def _title_overlay(text: str):
    img = Image.new("RGBA", (W, H), (0, 0, 0, 0))
    d = ImageDraw.Draw(img)
    try:
        font = ImageFont.truetype(FONT, 44)
    except Exception:
        font = ImageFont.load_default()
    bbox = d.textbbox((0, 0), text, font=font)
    tw = bbox[2] - bbox[0]
    th = bbox[3] - bbox[1]
    tx = (W - tw) // 2
    ty = H - 220
    d.rounded_rectangle([tx - 40, ty - 26, tx + tw + 40, ty + th + 26], radius=10,
                        fill=(0, 0, 0, 130))
    d.text((tx + 2, ty + 2), text, font=font, fill=(0, 0, 0, 180))
    d.text((tx, ty), text, font=font, fill=(255, 255, 255, 255))
    return np.array(img).astype(np.float32)


def _still_frame(img: np.ndarray, t: float, dur: float, move: str, rng, grade, title_ovl=None):
    n = len(img)
    p = t / dur
    s, cx, cy, blur, flash, dark = sc._motion_state(move, t, dur, rng)
    base = Image.fromarray(img)
    iw, ih = base.size
    cw, ch = int(iw / s), int(ih / s)
    cxw = int(iw / 2 + cx * iw)
    cyh = int(ih / 2 + cy * ih)
    x0 = max(0, min(iw - cw, cxw - cw // 2))
    y0 = max(0, min(ih - ch, cyh - ch // 2))
    crop = base.crop((x0, y0, x0 + cw, y0 + ch)).resize((W, H), Image.LANCZOS)

    arr = np.asarray(crop, dtype=np.float32)
    arr *= _vignette()
    arr[..., 0] *= grade[0]
    arr[..., 1] *= grade[1]
    arr[..., 2] *= grade[2]
    arr *= dark
    grain = (rng.standard_normal((H, W, 1)) * 5.5).astype(np.float32)
    arr += grain
    if title_ovl is not None:
        a = max(0.0, min(1.0, (t - 0.4) / 0.6, (dur - t) / 0.6))
        alpha = (title_ovl[..., 3:4] * a).astype(np.float32)
        arr += title_ovl[..., :3] * alpha
    if flash > 0:
        arr += (255 - arr) * flash * 0.8
    return np.clip(arr, 0, 255).astype(np.uint8)


def render_hero(scene, rng: np.random.Generator) -> Path:
    img = np.array(Image.open(STORY / f"{scene['src']}.png").convert("RGB"))
    title = _title_overlay(scene["title"]) if scene.get("title") else None
    dur = scene["dur"]

    def make_frame(t):
        return _still_frame(img, t, dur, scene["move"], rng, scene["grade"], title)

    clip = VideoClip(make_frame, duration=dur).with_fps(VIDEO_FPS)
    out = TEMP_DIR / f"film_{scene['name']}.mp4"
    clip.write_videofile(str(out), codec=VIDEO_CODEC, fps=VIDEO_FPS,
                         pixel_format=VIDEO_PIXFMT, bitrate=VIDEO_BITRATE,
                         preset="medium", ffmpeg_params=["-allow_sw", "1"],
                         logger=None, audio=False)
    return out


def render_stock(scene, paths, rng) -> Path:
    dur = scene["dur"]
    base = VideoFileClip(str(paths[0]))
    if base.duration < dur:
        base = concatenate_videoclips([base] * int(np.ceil(dur / base.duration))).subclipped(0, dur)
    else:
        start = rng.uniform(0, base.duration - dur)
        base = base.subclipped(start, start + dur)
    flash = FLASH_MAP.get(scene["name"])
    clip = base.transform(lambda gf, t: sc._transform(gf, t, scene["move"], dur, rng, flash, scene["grade"]))
    out = TEMP_DIR / f"film_{scene['name']}.mp4"
    clip.write_videofile(str(out), codec=VIDEO_CODEC, fps=VIDEO_FPS,
                         pixel_format=VIDEO_PIXFMT, bitrate=VIDEO_BITRATE,
                         preset="medium", ffmpeg_params=["-allow_sw", "1"],
                         logger=None, audio=False)
    base.close()
    return out


def concat_scenes(paths) -> Path:
    listfile = TEMP_DIR / "film_concat.txt"
    listfile.write_text("".join(f"file '{p.resolve()}'\n" for p in paths))
    out = TEMP_DIR / "film_visual.mp4"
    subprocess.run(["ffmpeg", "-y", "-f", "concat", "-safe", "0", "-i", str(listfile),
                    "-c", "copy", str(out)], check=True, capture_output=True)
    return out


def build_audio(total: float, voice_paths) -> np.ndarray:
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

    # atmosphere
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

    for (at, text), (path, d) in voice_paths.items():
        clip = AudioFileClip(str(path))
        arr = clip.to_soundarray(fps=sc.SR).mean(axis=1)
        add(sc._norm(np.asarray(arr, dtype=np.float64)) * 1.05, at, 1.0)
        clip.close()

    add(sc._norm(sc.build_music(total, impact_at=82.5, riser2_at=79.5)) * 0.5, 0.0, 1.0)
    return buf


def fetch_stock_for(scene_name, dur):
    q = {
        "van_getaway": ["armored truck", "security van driving", "police car lights night", "city street dusk"],
        "swing_pov": ["aerial city buildings", "drone flying over city night", "city canyons aerial", "new york night aerial"],
        "swing_low": ["city street traffic night", "city traffic aerial", "highway traffic night", "street cars night"],
        "crash": ["dust explosion", "sand dust", "construction dust explosion", "gravel pile"],
    }[scene_name]
    for query in q:
        for item in sc._pexels_search(query, count=3):
            path = sc._download(item["url"], f"film_{scene_name}.mp4")
            if path:
                return [path]
    return []


def main():
    total = sum(s["dur"] for s in SCENES)
    print(f"  Spider-Man FILM — {total:.0f}s across {len(SCENES)} scenes\n")

    print("  Generating voice lines...")
    all_lines = [(at, txt, sc.DEEP_VOICE, "-25Hz", "-5%") for at, txt in VO_LINES] + SHOUT_LINES
    vp = {}
    for at, text, voice, pitch, rate in all_lines:
        key = f"{voice}|{text[:24]}".replace(" ", "_").replace("?", "").replace("!", "").replace("'", "")
        out = TEMP_DIR / f"spider_vo_{key}.mp3"
        if not out.exists():
            import asyncio
            asyncio.run(sc._tts(text, out, voice, pitch, rate))
        from moviepy import AudioFileClip
        vp[(at, text)] = (out, AudioFileClip(str(out)).duration)

    print("  Rendering scenes...")
    paths, durations = [], []
    missing = []
    for scene in SCENES:
        if scene["kind"] == "hero":
            if not (STORY / f"{scene['src']}.png").exists():
                missing.append(scene["name"])
                continue
            out = render_hero(scene, np.random.default_rng(sum(ord(c) for c in scene["name"])))
        else:
            stock = fetch_stock_for(scene["name"], scene["dur"])
            if not stock:
                missing.append(scene["name"])
                continue
            out = render_stock(scene, stock, random.Random(scene["name"]))
        paths.append(out)
        durations.append(scene["dur"])
        print(f"    {scene['name']:12s} rendered")

    if missing:
        print(f"  !! missing keyframes/stock for: {missing} — waiting? aborting")
        return

    print("  Cutting scenes (hard cuts)...")
    visual = concat_scenes(paths)

    print("  Building audio...")
    audio = build_audio(total, vp)
    wav = TEMP_DIR / "film_audio.wav"
    sc.write_wav(audio, wav)

    print("  Muxing final...")
    out = OUTPUT_DIR / "spiderman_film.mp4"
    subprocess.run(["ffmpeg", "-y", "-i", str(visual), "-i", str(wav),
                    "-c:v", "copy", "-c:a", "aac", "-b:a", "192k",
                    "-af", "loudnorm=I=-14:TP=-1.5:LRA=11",
                    "-movflags", "+faststart", str(out)], check=True, capture_output=True)
    print(f"\n  ✅ Done: {out} ({out.stat().st_size / 1e6:.1f} MB, {total:.0f}s)")


if __name__ == "__main__":
    main()
