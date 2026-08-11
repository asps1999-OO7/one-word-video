# AI Video Studio

Free, local, AI-powered faceless video pipeline for Apple Silicon. Generates narrated videos with stock footage, animated text, ambient music, and auto-publishes to YouTube and Instagram.

## How it works

```
Topic → Local LLM (Ollama) generates script
      → Edge-TTS generates voiceover
      → Pexels API fetches matching stock video clips
      → FFmpeg + Pillow assembles video with Ken Burns + captions + music
      → YouTube Data API publishes to YouTube
      → Meta Graph API publishes to Instagram Reels
```

## Requirements

- Mac with Apple Silicon (M1/M2/M3/M4)
- 4GB+ free RAM for LLM
- Python 3.12+

## Quick start

```bash
# 1. Install system dependencies
brew install ollama ffmpeg

# 2. Pull LLM (2GB download - one time)
ollama pull llama3.2

# 3. Set up Python
python3 -m venv .venv
source .venv/bin/activate
pip install -r requirements.txt

# 4. Add API keys - copy and edit .env
cp .env.example .env
# Get a free Pexels API key: https://www.pexels.com/api/
# Add it to PEXELS_API_KEY in .env
```

## Usage

```bash
# Generate one video (random topic)
python main.py

# Specific topic
python main.py --topic "discipline"

# Generate and publish to YouTube
python main.py --topic "success" --publish

# Schedule daily posting (at 08:00)
python main.py --schedule

# Upload an existing video
python main.py --upload output/my_video.mp4
```

## Output

Videos are 1080×1920 (vertical / 9:16), encoded with Apple Silicon hardware encoder (`h264_videotoolbox`). Each video includes:

- **Ken Burns effect** — slow zoom animation on stock footage
- **Animated quote** — centered text with drop shadow, fades in/out
- **Phrase captions** — bottom of screen with rounded dark background
- **Background music** — auto-generated ambient chords matching the script's mood
- **Audio ducking** — background music volume lowered under narration

## YouTube publishing

### First-time setup (one-time)

1. Go to https://console.cloud.google.com/
2. Create a project → Enable **YouTube Data API v3**
3. Credentials → OAuth 2.0 Client IDs → **Desktop app**
4. Download the JSON and save as `client_secret.json` in this folder
5. Run `python main.py --publish` — your browser will open for authentication
6. After authorizing, the token is cached — subsequent uploads are automatic

### Scheduling

```bash
python main.py --schedule
```

This creates a video immediately and schedules daily posts at 08:00. Edit `POSTING_TIME` in `config.py` to change the time.

## Instagram publishing

The pipeline supports two methods:

### Method 1: Meta Graph API (recommended)

Official API — won't get blocked. Requires a one-time setup:

1. Convert Instagram to **Creator/Business account**
2. Create a **Facebook Page** and link your Instagram to it
3. Go to https://developers.facebook.com/ → Create App → **Business**
4. Add **Instagram Graph API** product
5. In Graph API Explorer, generate a **User Token** with permissions:
   - `instagram_basic`, `instagram_content_publish`
   - `pages_manage_posts`, `pages_read_engagement`
6. Discover your IG User ID:
   ```bash
   source .venv/bin/activate
   python3 -c "from uploader import _setup_instagram; _setup_instagram()"
   ```
7. Add both to `.env`:
   ```
   META_ACCESS_TOKEN=<your_token>
   META_IG_USER_ID=<your_ig_user_id>
   ```

### Method 2: instagrapi (fallback)

Add Instagram credentials to `.env` — less reliable, may trigger security blocks:
```
INSTAGRAM_USERNAME=your_username
INSTAGRAM_PASSWORD=your_password
```

## Project structure

```
aivid/
├── main.py              # Entry point — run, schedule, upload
├── config.py            # All settings (video, paths, APIs)
├── script_generator.py  # Local LLM via Ollama → script
├── tts_generator.py     # Edge-TTS → narration MP3
├── stock_fetcher.py     # Pexels API → stock video clips
├── renderer.py          # MoviePy + FFmpeg → Ken Burns + captions
├── music_fetcher.py     # Ambient music generation (no copyright)
├── uploader.py          # YouTube + Instagram publishing
├── requirements.txt
├── .env                 # API keys (Pexels, YouTube, Instagram)
├── .env.example         # Template for .env
└── output/              # Generated videos
```

## Config

Key settings in `config.py`:

| Setting | Default | Notes |
|---|---|---|
| `LLM_MODEL` | `llama3.2` | Swap to `qwen3:8b`, `gemma3:12b`, `mistral` |
| `VIDEO_WIDTH/HEIGHT` | 1080×1920 | 9:16 vertical for Shorts/Reels |
| `VIDEO_CODEC` | `h264_videotoolbox` | Apple Silicon hardware encoder |
| `TTS_VOICE` | `en-US-JennyNeural` | Edge-TTS neural voice |
| `TTS_RATE` | `+0%` | Adjust for duration: `-10%` slows down |
| `BGM_VOLUME` | `0.08` | 8% — background under narration |
| `POSTING_TIME` | `08:00` | Daily schedule time |

## Cost

| Component | Cost | Notes |
|---|---|---|
| Ollama (Llama 3.2) | $0 | Local, runs on your Mac |
| Edge-TTS | $0 | Microsoft's free neural TTS API |
| Pexels stock footage | $0 | Free tier: 200 req/hr, 20K/month |
| YouTube upload | $0 | YouTube Data API — free quota |
| Instagram upload | $0 | Meta Graph API — free |
| Ambient music | $0 | Generated locally with Python + numpy |

**Total: $0.00**

## Upgrading the LLM

Edit `config.py` to use a different model:

```python
LLM_MODEL = "qwen3:8b"      # Better at following format instructions
LLM_MODEL = "gemma3:12b"     # Larger, better quality
```

Pull it first:
```bash
ollama pull qwen3:8b
```

## Possible improvements

- [ ] SRT/ASS subtitles for word-level caption highlighting
- [ ] FLUX / Stable Diffusion for AI-generated images instead of stock
- [ ] More transition types (slide, wipe, fade-to-black)
- [ ] Intro/outro bumper clips
- [ ] Multi-voice narration (different speakers per segment)
- [ ] Automated thumbnail generation
- [ ] TikTok upload support
