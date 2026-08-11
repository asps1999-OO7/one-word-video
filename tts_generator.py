import asyncio
from pathlib import Path
import edge_tts
from config import TEMP_DIR, TTS_VOICE, TTS_RATE as DEFAULT_RATE, TTS_PITCH, TTS_VOLUME


async def _generate(text: str, output_path: str, rate: str, voice: str, pitch: str) -> Path:
    """Generate narration MP3 + word-timed SRT subtitle file."""
    communicate = edge_tts.Communicate(
        text,
        voice,
        rate=rate,
        volume=TTS_VOLUME,
        pitch=pitch,
        boundary="WordBoundary",
    )
    submaker = edge_tts.SubMaker()
    audio_path = Path(output_path)
    with open(audio_path, "wb") as f:
        async for chunk in communicate.stream():
            if chunk["type"] == "audio":
                f.write(chunk["data"])
            elif chunk["type"] in ("WordBoundary", "SentenceBoundary"):
                submaker.feed(chunk)

    srt_path = audio_path.with_suffix(".srt")
    srt_path.write_text(submaker.get_srt(), encoding="utf-8")
    return srt_path


def generate_narration(text: str, filename: str = "narration.mp3", rate: str = None, voice: str = None, pitch: str = None) -> Path:
    out = TEMP_DIR / filename
    asyncio.run(_generate(text, str(out), rate or DEFAULT_RATE, voice or TTS_VOICE, pitch or TTS_PITCH))
    return out
