import subprocess
from pathlib import Path

import numpy as np

from config import TEMP_DIR, ASSETS_DIR

YOUTUBE_AUDIO_LIBRARY_TRACKS = {
    "uplifting": "https://www.youtube.com/watch?v=3Nrf2MGV7eE",
    "calm": "https://www.youtube.com/watch?v=lJbSNvRiPOQ",
    "inspiring": "https://www.youtube.com/watch?v=0J2QdDbelmY",
    "soft": "https://www.youtube.com/watch?v=KGb3Z5qCKU0",
    "hopeful": "https://www.youtube.com/watch?v=MjBmWnAfaI8",
}


def _generate_ambient(duration_secs: float, mood: str = "uplifting") -> Path:
    sample_rate = 44100
    n_samples = int(duration_secs * sample_rate)

    chords = {
        "uplifting": [
            [261.63, 329.63, 392.00],
            [293.66, 369.99, 440.00],
            [349.23, 440.00, 523.25],
            [261.63, 329.63, 392.00],
        ],
        "calm": [
            [261.63, 329.63, 392.00],
            [220.00, 277.18, 329.63],
            [246.94, 311.13, 369.99],
            [261.63, 329.63, 392.00],
        ],
        "inspiring": [
            [261.63, 329.63, 392.00],
            [392.00, 493.88, 587.33],
            [349.23, 440.00, 523.25],
            [261.63, 329.63, 392.00],
        ],
        "mysterious": [
            [110.00, 146.83, 185.00],
            [98.00, 123.47, 155.56],
            [103.83, 138.59, 174.61],
            [110.00, 146.83, 185.00],
        ],
        "awe": [
            [196.00, 261.63, 392.00],
            [220.00, 293.66, 440.00],
            [196.00, 261.63, 392.00],
            [174.61, 261.63, 392.00],
        ],
        "dark": [
            [65.41, 98.00, 130.81],
            [73.42, 110.00, 146.83],
            [69.30, 103.83, 138.59],
            [65.41, 98.00, 130.81],
        ],
        "wonder": [
            [196.00, 261.63, 329.63],
            [220.00, 293.66, 369.99],
            [261.63, 329.63, 392.00],
            [196.00, 261.63, 329.63],
        ],
    }

    volume_map = {
        "uplifting": 0.20,
        "calm": 0.15,
        "inspiring": 0.20,
        "mysterious": 0.10,
        "awe": 0.12,
        "dark": 0.06,
        "wonder": 0.12,
    }

    freq_table = chords.get(mood, chords["uplifting"])
    samples = np.zeros(n_samples, dtype=np.float32)
    seg_len = n_samples // len(freq_table)

    for ci, chord_freqs in enumerate(freq_table):
        start = ci * seg_len
        end = n_samples if ci == len(freq_table) - 1 else (ci + 1) * seg_len
        seg = end - start
        t = np.arange(seg, dtype=np.float32) / sample_rate

        wave = np.zeros(seg, dtype=np.float32)
        for freq in chord_freqs:
            wave += 0.12 * np.sin(2 * np.pi * freq * t)
            wave += 0.04 * np.sin(4 * np.pi * freq * t)

        fade = int(seg * 0.15)
        wave[:fade] *= np.arange(fade, dtype=np.float32) / fade
        wave[-fade:] *= np.arange(fade, 0, -1, dtype=np.float32) / fade
        samples[start:end] = wave

    vol = volume_map.get(mood, 0.12)
    peak = np.max(np.abs(samples))
    if peak > 0:
        samples = samples / peak * vol

    import wave as wav_module

    out = TEMP_DIR / "generated_bgm.wav"
    with wav_module.open(str(out), "w") as wf:
        wf.setnchannels(1)
        wf.setsampwidth(2)
        wf.setframerate(sample_rate)
        wf.writeframes((samples * 32767).astype(np.int16).tobytes())
    return out


def fetch_music(duration_secs: float, mood: str = "uplifting") -> Path | None:
    local_files = list(ASSETS_DIR.rglob("*.mp3")) + list(ASSETS_DIR.rglob("*.wav"))
    if local_files:
        import random as rnd
        return rnd.choice(local_files)

    print("  No local music found. Generating ambient background...")
    return _generate_ambient(duration_secs, mood)
