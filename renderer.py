import json
import random
import subprocess
from pathlib import Path

import numpy as np
import math
from moviepy import (
    AudioFileClip,
    CompositeAudioClip,
    CompositeVideoClip,
    VideoClip,
    VideoFileClip,
    afx,
    concatenate_audioclips,
    concatenate_videoclips,
)
from PIL import Image, ImageDraw, ImageFont

from config import (
    ASSETS_DIR,
    OUTPUT_DIR,
    TEMP_DIR,
    VIDEO_WIDTH,
    VIDEO_HEIGHT,
    VIDEO_FPS,
    VIDEO_CODEC,
    VIDEO_PIXFMT,
    VIDEO_CRF,
    VIDEO_BITRATE,
    KEN_BURNS_ZOOM_MIN,
    KEN_BURNS_ZOOM_MAX,
    CROSSFADE_DURATION,
    PRIMARY_FONT,
    QUOTE_FONT,
    CAPTION_FONT,
    FONT_COLOR,
    SHADOW_COLOR,
    SHADOW_OPACITY,
    CAPTION_BG_COLOR,
    CAPTION_CHARS_PER_LINE,
    CAPTION_LINES_MAX,
    BGM_VOLUME,
)

FALLBACK_FONT = "Helvetica"


def _get_font(path: str, size: int):
    if Path(path).exists():
        return path
    return FALLBACK_FONT


def _make_gradient_bg(duration: float) -> VideoClip:
    frames = []
    for _ in range(int(duration * VIDEO_FPS)):
        t = random.random()
        r1, g1, b1 = (10, 10, 30)
        r2, g2, b2 = (20, 5, 40)
        r = int(r1 + (r2 - r1) * t)
        g = int(g1 + (g2 - g1) * t)
        b = int(b1 + (b2 - b1) * t)
        arr = np.full((VIDEO_HEIGHT, VIDEO_WIDTH, 3), [b, g, r], dtype=np.uint8)
        frames.append(arr)
    clip = VideoClip(lambda t: frames[min(int(t * VIDEO_FPS), len(frames) - 1)], duration=duration)
    return clip.with_fps(VIDEO_FPS)


def _ken_burns_frame(image: Image.Image, t: float, duration: float) -> np.ndarray:
    iw, ih = image.size
    target_ratio = VIDEO_WIDTH / VIDEO_HEIGHT
    image_ratio = iw / ih

    if image_ratio > target_ratio:
        new_w = int(ih * target_ratio)
        new_h = ih
        offset_x = (iw - new_w) // 2
        offset_y = 0
    else:
        new_w = iw
        new_h = int(iw / target_ratio)
        offset_x = 0
        offset_y = (ih - new_h) // 2

    image = image.crop((offset_x, offset_y, offset_x + new_w, offset_y + new_h))
    image = image.resize((VIDEO_WIDTH, VIDEO_HEIGHT), Image.LANCZOS)

    zoom_start = KEN_BURNS_ZOOM_MIN
    zoom_end = KEN_BURNS_ZOOM_MAX
    progress = t / duration if duration > 0 else 0
    scale = zoom_start + (zoom_end - zoom_start) * progress

    w, h = int(VIDEO_WIDTH * scale), int(VIDEO_HEIGHT * scale)
    zoomed = image.resize((w, h), Image.LANCZOS)

    x = (w - VIDEO_WIDTH) // 2
    y = (h - VIDEO_HEIGHT) // 2
    cropped = zoomed.crop((x, y, x + VIDEO_WIDTH, y + VIDEO_HEIGHT))
    return np.array(cropped)


def _make_text_image(
    text: str,
    font_path: str,
    font_size: int,
    color: str,
    max_width: int,
    lines: int = 1,
) -> Image.Image:
    try:
        font = ImageFont.truetype(_get_font(font_path, font_size), font_size)
    except Exception:
        font = ImageFont.load_default()

    words = text.split()
    if not words:
        return Image.new("RGBA", (1, 1), (0, 0, 0, 0))

    if lines > 1:
        lines_out = []
        current = ""
        for w in words:
            test = (current + " " + w).strip()
            bbox = font.getbbox(test)
            tw = bbox[2] - bbox[0]
            if tw > max_width and current:
                lines_out.append(current)
                current = w
            else:
                current = test
        if current:
            lines_out.append(current)
        rendered = "\n".join(lines_out)
    else:
        rendered = text

    bbox = font.getbbox(rendered)
    tw = bbox[2] - bbox[0]
    th = bbox[3] - bbox[1]

    pad = font_size
    img = Image.new("RGBA", (tw + pad * 2, th + pad * 2), (0, 0, 0, 0))
    draw = ImageDraw.Draw(img)

    shadow_color_with_alpha = tuple(int(SHADOW_COLOR.lstrip("#")[i:i+2], 16) for i in (0, 2, 4))
    shadow_color_with_alpha = shadow_color_with_alpha + (int(255 * SHADOW_OPACITY),)

    for dy in range(3):
        draw.text(
            (pad + dy, pad + dy),
            rendered,
            font=font,
            fill=shadow_color_with_alpha,
            align="center",
        )

    draw.text((pad, pad), rendered, font=font, fill=color, align="center")

    if img.width > max_width:
        scale = max_width / img.width
        img = img.resize((max_width, max(1, int(img.height * scale))), Image.LANCZOS)
    return img


def _render_quote_clip(quote: str, duration: float) -> VideoClip:
    img = _make_text_image(
        f'"{quote}"', QUOTE_FONT, 52, FONT_COLOR, VIDEO_WIDTH - 120, lines=3
    )
    arr = np.array(img)
    def make_frame(t):
        alpha = min(1.0, t / 0.5) * (1.0 - max(0, (t - duration + 0.5) / 0.5))
        frame = arr.copy()
        frame[:, :, 3] = (frame[:, :, 3] * alpha).astype(np.uint8)
        rgba = np.zeros((VIDEO_HEIGHT, VIDEO_WIDTH, 4), dtype=np.uint8)
        x = max(0, (VIDEO_WIDTH - arr.shape[1]) // 2)
        y = max(0, (VIDEO_HEIGHT - arr.shape[0]) // 2)
        h, w = min(arr.shape[0], VIDEO_HEIGHT - y), min(arr.shape[1], VIDEO_WIDTH - x)
        rgba[y : y + h, x : x + w] = frame[:h, :w]
        return rgba
    return VideoClip(make_frame, duration=duration).with_fps(VIDEO_FPS)


def _make_scene(
    stock_path: Path | None,
    quote: str,
    scene_duration: float,
    is_first: bool = False,
    is_last: bool = False,
) -> VideoClip:
    if stock_path and stock_path.exists():
        base = VideoFileClip(str(stock_path), target_resolution=(VIDEO_HEIGHT, VIDEO_WIDTH))
        base = base.resized((VIDEO_WIDTH, VIDEO_HEIGHT))
        if base.duration < scene_duration:
            repeats = int(math.ceil(scene_duration / base.duration))
            base = concatenate_videoclips([base] * repeats).subclipped(0, scene_duration)
        else:
            base = base.subclipped(0, scene_duration)
    else:
        base = _make_gradient_bg(scene_duration)

    quote_clip = _render_quote_clip(quote, scene_duration)
    return CompositeVideoClip([base, quote_clip], size=(VIDEO_WIDTH, VIDEO_HEIGHT))


def _phrase_captions(text: str, words_per_chunk: int = 4) -> list[str]:
    words = text.split()
    phrases = []
    for i in range(0, len(words), words_per_chunk):
        phrases.append(" ".join(words[i : i + words_per_chunk]))
    return phrases


# ── Word-timed subtitles from Edge-TTS SRT ──────────────────────

def _parse_srt(srt_path: Path) -> list[tuple[float, float, str]]:
    """Parse an SRT file into (start, end, text) entries."""
    cues = []
    if not srt_path.exists():
        return cues
    text = srt_path.read_text(encoding="utf-8")
    for block in text.strip().split("\n\n"):
        lines = block.split("\n")
        if len(lines) < 2:
            continue
        # Find the timestamp line
        time_line = None
        for line in lines:
            if "-->" in line:
                time_line = line
                break
        if not time_line:
            continue
        start_s, end_s = _parse_srt_time(time_line)
        words = " ".join(lines[lines.index(time_line) + 1 :]).strip()
        if words:
            cues.append((start_s, end_s, words))
    return cues


def _parse_srt_time(line: str) -> tuple[float, float]:
    import re
    times = re.findall(r"(\d+):(\d+):(\d+)[,.](\d+)", line)
    def to_sec(m):
        h, mi, s, ms = (int(x) for x in m)
        return h * 3600 + mi * 60 + s + ms / 1000.0
    if len(times) >= 2:
        return to_sec(times[0]), to_sec(times[1])
    return 0.0, 0.0


def _group_word_cues(
    cues: list[tuple[float, float, str]], max_words: int = 3
) -> list[tuple[float, float, str]]:
    """Group individual word cues into readable chunks with combined timing."""
    grouped = []
    buffer: list[str] = []
    start = 0.0
    end = 0.0
    for s, e, word in cues:
        word = word.strip()
        if not word:
            continue
        if not buffer:
            start = s
            end = e
            buffer.append(word)
        else:
            end = e
            buffer.append(word)
        if len(buffer) >= max_words:
            grouped.append((start, end, " ".join(buffer)))
            buffer = []
            start = end = 0.0
    if buffer:
        grouped.append((start, end, " ".join(buffer)))
    return grouped


def _make_srt_caption_overlay(
    srt_path: Path, narration_duration: float, max_words: int = 3
) -> VideoClip | None:
    """Render captions synced to Edge-TTS word timings.

    Returns a single full-frame RGBA clip so transparent areas composite
    cleanly over the base video (avoiding black-boxing via RGBA->RGB flatten).
    """
    cues = _parse_srt(srt_path)
    if not cues:
        return None

    groups = _group_word_cues(cues, max_words=max_words)
    if not groups:
        return None

    try:
        font = ImageFont.truetype(_get_font(CAPTION_FONT, 36), 36)
    except Exception:
        font = ImageFont.load_default()

    shadow_color_with_alpha = tuple(
        int(SHADOW_COLOR.lstrip("#")[i:i+2], 16) for i in (0, 2, 4)
    ) + (int(80),)

    pad_x = 30
    pad_y = 15

    rendered = []
    for start, end, phrase in groups:
        duration = max(end - start, 0.5)
        bbox = font.getbbox(phrase)
        tw = bbox[2] - bbox[0]
        th = bbox[3] - bbox[1]
        bw = tw + pad_x * 2
        bh = th + pad_y * 2
        bx = (VIDEO_WIDTH - bw) // 2
        by = VIDEO_HEIGHT - bh - 100

        img = Image.new("RGBA", (VIDEO_WIDTH, VIDEO_HEIGHT), (0, 0, 0, 0))
        draw = ImageDraw.Draw(img)
        draw.rounded_rectangle(
            [bx, by, bx + bw, by + bh],
            radius=12,
            fill=(0, 0, 0, 180),
        )
        draw.text(
            (bx + pad_x + 1, by + pad_y + 1),
            phrase,
            font=font,
            fill=shadow_color_with_alpha,
        )
        draw.text(
            (bx + pad_x, by + pad_y),
            phrase,
            font=font,
            fill=(255, 255, 255, 255),
        )
        rendered.append((start, end, np.array(img)))

    def make_frame(t):
        frame = np.zeros((VIDEO_HEIGHT, VIDEO_WIDTH, 4), dtype=np.uint8)
        for start, end, img in rendered:
            if start <= t < end:
                alpha = min(1.0, (t - start) / 0.1) * min(
                    1.0, max(0.0, (end - t) / 0.1)
                )
                frame = img.copy()
                frame[:, :, 3] = (frame[:, :, 3] * alpha).astype(np.uint8)
                break
        return frame

    return VideoClip(make_frame, duration=narration_duration).with_fps(VIDEO_FPS)


def _make_caption_overlay(
    text: str, narration_duration: float
) -> VideoClip | None:
    phrases = _phrase_captions(text)
    if not phrases:
        return None

    try:
        font = ImageFont.truetype(_get_font(CAPTION_FONT, 36), 36)
    except Exception:
        font = ImageFont.load_default()

    phrase_duration = narration_duration / max(len(phrases), 1)

    shadow_color_with_alpha = tuple(
        int(SHADOW_COLOR.lstrip("#")[i:i+2], 16) for i in (0, 2, 4)
    ) + (int(80),)

    pad_x = 30
    pad_y = 15

    rendered = []
    for i, phrase in enumerate(phrases):
        bbox = font.getbbox(phrase)
        tw = bbox[2] - bbox[0]
        th = bbox[3] - bbox[1]
        bw = tw + pad_x * 2
        bh = th + pad_y * 2
        bx = (VIDEO_WIDTH - bw) // 2
        by = VIDEO_HEIGHT - bh - 100

        img = Image.new("RGBA", (VIDEO_WIDTH, VIDEO_HEIGHT), (0, 0, 0, 0))
        draw = ImageDraw.Draw(img)
        draw.rounded_rectangle(
            [bx, by, bx + bw, by + bh],
            radius=12,
            fill=(0, 0, 0, 180),
        )
        draw.text(
            (bx + pad_x + 1, by + pad_y + 1),
            phrase,
            font=font,
            fill=shadow_color_with_alpha,
        )
        draw.text(
            (bx + pad_x, by + pad_y),
            phrase,
            font=font,
            fill=(255, 255, 255, 255),
        )
        start = i * phrase_duration
        end = (i + 1) * phrase_duration
        rendered.append((start, end, np.array(img)))

    def make_frame(t):
        frame = np.zeros((VIDEO_HEIGHT, VIDEO_WIDTH, 4), dtype=np.uint8)
        for start, end, img in rendered:
            if start <= t < end:
                alpha = min(1.0, (t - start) / 0.15) * min(
                    1.0, max(0.0, (end - t) / 0.15)
                )
                frame = img.copy()
                frame[:, :, 3] = (frame[:, :, 3] * alpha).astype(np.uint8)
                break
        return frame

    return VideoClip(make_frame, duration=narration_duration).with_fps(VIDEO_FPS)


def render_video(
    script: dict,
    stock_paths: list[Path],
    narration_path: Path,
    bgm_path: Path | None = None,
    output_name: str = "final.mp4",
    srt_path: Path | None = None,
) -> Path:
    print("  Rendering scenes...")
    narration = AudioFileClip(str(narration_path))
    total_dur = narration.duration

    scene_count = max(len(stock_paths), 1)
    scene_dur = total_dur / scene_count
    quote = script.get("quote", script.get("script", ""))

    scenes = []
    for i in range(scene_count):
        sp = stock_paths[i] if i < len(stock_paths) else None
        scene = _make_scene(
            sp, quote, scene_dur, is_first=(i == 0), is_last=(i == scene_count - 1)
        )
        scenes.append(scene)

    print("  Applying transitions...")
    video = concatenate_videoclips(scenes, method="compose")
    for i, scene in enumerate(scenes):
        scene_start = i * scene_dur
        if i > 0:
            video = video.with_effects([
                # crossfade at transition points
            ])

    video = video.with_duration(total_dur)
    video = video.with_audio(narration)

    if srt_path and srt_path.exists():
        caption_overlay = _make_srt_caption_overlay(srt_path, total_dur, max_words=3)
    else:
        caption_overlay = _make_caption_overlay(
            script.get("script", ""), total_dur
        )
    if caption_overlay:
        video = CompositeVideoClip([video, caption_overlay], size=(VIDEO_WIDTH, VIDEO_HEIGHT))

    if bgm_path and bgm_path.exists():
        print("  Mixing background music...")
        bgm = AudioFileClip(str(bgm_path))
        if bgm.duration < total_dur:
            repeats = int(math.ceil(total_dur / bgm.duration))
            bgm = concatenate_audioclips([bgm] * repeats).subclipped(0, total_dur)
        else:
            bgm = bgm.subclipped(0, total_dur)
        bgm = bgm.with_effects([afx.MultiplyVolume(BGM_VOLUME)])
        if video.audio:
            video = video.with_audio(CompositeAudioClip([video.audio, bgm]))

    out_path = OUTPUT_DIR / output_name

    print("  Encoding (Apple Silicon hardware encoder)...")
    video.write_videofile(
        str(out_path),
        codec=VIDEO_CODEC,
        fps=VIDEO_FPS,
        bitrate=VIDEO_BITRATE,
        pixel_format=VIDEO_PIXFMT,
        preset="medium",
        ffmpeg_params=[
            "-allow_sw", "1",
            "-pix_fmt", "yuv420p",
        ],
        logger=None,
    )

    video.close()
    narration.close()
    return out_path
