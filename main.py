#!/usr/bin/env python3
"""
AI Video Studio — Free, local faceless video pipeline for Apple Silicon.
Generates motivational quote videos and publishes to YouTube + Instagram.

Usage:
    python main.py                          # Interactive mode
    python main.py --topic "success"        # Generate one video
    python main.py --topic "discipline" --schedule   # Schedule daily posting
    python main.py --upload "output/final.mp4"       # Upload existing video
"""

import argparse
import json
import random
import sys
from datetime import datetime
from pathlib import Path

import schedule
import time

from config import OUTPUT_DIR, TEMP_DIR, ASSETS_DIR, POSTING_SCHEDULE, POSTING_TIME
from music_fetcher import fetch_music
from script_generator import generate_script
from tts_generator import generate_narration
from stock_fetcher import fetch_stock_videos
from renderer import render_video
from uploader import upload_youtube, upload_instagram


def banner():
    print(r"""
  ╔══════════════════════════════════╗
  ║     AI Video Studio v1.0         ║
  ║  Free • Local • Apple Silicon    ║
  ╚══════════════════════════════════╝
    """)


def create_video(topic: str = None, publish: bool = False, output_name: str = None, duration_target: int = 60) -> Path:
    if not topic:
        topics = [
            "success and perseverance",
            "overcoming fear",
            "discipline and focus",
            "self-belief",
            "never giving up",
            "hard work pays off",
            "embracing change",
            "leadership",
            "gratitude",
            "taking action",
        ]
        topic = random.choice(topics)

    print(f"\n  Topic: {topic}")
    print("  Generating script...")
    script = generate_script(topic)

    if not script["script"]:
        print("  Script generation failed. Check Ollama is running.")
        print("  Install: brew install ollama && ollama pull llama3.2")
        return None

    print(f'  Script: {script["script"][:80]}...')
    print("  Generating voiceover...")
    word_count = len(script["script"].split())
    import math
    # Deep slow voice speaks ~2.2 wps at 0% rate; target is ~1.5 wps for dramatic 60s
    estimated_base_duration = word_count / 2.2
    ideal_rate = int(((estimated_base_duration / duration_target) - 1) * 100)
    ideal_rate = max(-10, min(20, ideal_rate))
    rate_str = f"{ideal_rate:+d}%"
    if ideal_rate != 0:
        print(f"  Adjusting TTS rate to {rate_str} for {duration_target}s target")
    narration = generate_narration(script["script"], rate=rate_str)
    srt_path = narration.with_suffix(".srt")

    print("  Fetching stock footage...")
    tags = script.get("tags", "nature,sunset")
    if topic:
        tags = topic + "," + tags
    scene_count = max(len(script["script"].split()) // 20, 5)
    stock_videos = fetch_stock_videos(
        tags, scene_count, topic_hint=topic, keywords=script.get("keywords")
    )
    print(f"  Got {len(stock_videos)} stock videos")

    print("  Rendering video...")
    mood = script.get("mood", "uplifting")
    bgm = fetch_music(duration_target + 10.0, mood)
    if output_name is None:
        ts = datetime.now().strftime("%Y%m%d_%H%M%S")
        output_name = f"motivation_{ts}.mp4"

    video = render_video(script, stock_videos, narration, bgm, output_name, srt_path)
    print(f"\n  ✅ Video saved: {video}")

    if publish:
        print("  Publishing to YouTube...")
        upload_youtube(video, script)
        print("  Publishing to Instagram...")
        caption = (
            f'{script.get("title", "Daily Motivation")}\n\n{script.get("script", "")[:150]}...\n\n'
            f'{script.get("tags", "#motivation")}\n\n'
            f'#motivation #inspiration #shorts #reels #viral'
        )
        upload_instagram(video, caption)

    return video


def run_once():
    banner()
    create_video(publish=True)


def run_scheduled():
    banner()
    print(f"  Scheduling: {POSTING_SCHEDULE} at {POSTING_TIME}")
    schedule.every().day.at(POSTING_TIME).do(run_once)

    print(f"  ⏰ Next post at {POSTING_TIME}. Press Ctrl+C to stop.\n")
    run_once()  # do one immediately
    while True:
        schedule.run_pending()
        time.sleep(60)


def main():
    parser = argparse.ArgumentParser(description="AI Video Studio")
    parser.add_argument("--topic", help="Topic for the script")
    parser.add_argument("--schedule", action="store_true", help="Run on schedule")
    parser.add_argument("--upload", help="Upload an existing video file")
    parser.add_argument("--publish", action="store_true", help="Publish after creation")
    parser.add_argument("--duration", type=int, default=60, help="Target duration in seconds")
    args = parser.parse_args()

    if args.upload:
        banner()
        v = Path(args.upload)
        if not v.exists():
            print(f"  File not found: {v}")
            sys.exit(1)
        script = {"title": "Daily Motivation", "description": "Daily motivation", "tags": "motivation", "quote": ""}
        ts = datetime.now().strftime("%Y-%m-%dT%H:%M:%S.000Z")
        upload_youtube(v, script, schedule_time=ts)
        upload_instagram(v, "#motivation #dailyinspiration")
        return

    if args.schedule:
        run_scheduled()
    else:
        banner()
        create_video(topic=args.topic, publish=args.publish, duration_target=args.duration)


if __name__ == "__main__":
    main()
