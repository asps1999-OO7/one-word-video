import os
from pathlib import Path
from dotenv import load_dotenv

load_dotenv()

BASE_DIR = Path(__file__).parent
OUTPUT_DIR = BASE_DIR / "output"
TEMP_DIR = BASE_DIR / "temp"
ASSETS_DIR = BASE_DIR / "assets"

for d in [OUTPUT_DIR, TEMP_DIR, ASSETS_DIR]:
    d.mkdir(exist_ok=True)

# ── Ollama (local LLM) ──────────────────────────────────────────
OLLAMA_HOST = os.getenv("OLLAMA_HOST", "http://localhost:11434")
LLM_MODEL = "llama3.2"  # or "qwen3:8b", "gemma3:12b", "mistral"
LLM_TEMPERATURE = 0.8
LLM_MAX_TOKENS = 2048

# ── Video dimensions ───────────────────────────────────────────
VIDEO_WIDTH = 1080
VIDEO_HEIGHT = 1920
VIDEO_FPS = 30
VIDEO_FORMAT = "mp4"
VIDEO_CODEC = "h264_videotoolbox"  # Apple Silicon hardware encoder
VIDEO_PIXFMT = "yuv420p"
VIDEO_CRF = 22
VIDEO_BITRATE = "8M"

# ── Ken Burns ──────────────────────────────────────────────────
KEN_BURNS_ZOOM_MIN = 1.00
KEN_BURNS_ZOOM_MAX = 1.12
KEN_BURNS_DURATION_MIN = 4
KEN_BURNS_DURATION_MAX = 8

# ── Transitions ────────────────────────────────────────────────
CROSSFADE_DURATION = 0.5

# ── Text styling ───────────────────────────────────────────────
PRIMARY_FONT = str(ASSETS_DIR / "Montserrat-Bold.ttf")
QUOTE_FONT = str(ASSETS_DIR / "Montserrat-SemiBold.ttf")
CAPTION_FONT = str(ASSETS_DIR / "Montserrat-Medium.ttf")
FONT_COLOR = "#FFFFFF"
SHADOW_COLOR = "#000000"
SHADOW_OPACITY = 0.6
CAPTION_BG_COLOR = (0, 0, 0, 180)  # RGBA

# ── TTS ─────────────────────────────────────────────────────────
TTS_VOICE = "en-US-ChristopherNeural"  # Deepest male voice for heavy narration
TTS_RATE = "-5%"                       # Mild slowdown (keeps gaps short)
TTS_PITCH = "-25Hz"                    # Lower pitch = heavier tone
TTS_VOLUME = "+0%"

# ── Stock footage ──────────────────────────────────────────────
PEXELS_API_KEY = os.getenv("PEXELS_API_KEY", "")
PEXELS_PER_PAGE = 15
PEXELS_VIDEO_QUALITY = "large"  # large = 1080p
PIXABAY_API_KEY = os.getenv("PIXABAY_API_KEY", "")  # optional free key: pixabay.com
COVERR_API_KEY = os.getenv("COVERR_API_KEY", "")    # optional free key: coverr.co

# ── Music ───────────────────────────────────────────────────────
BGM_VOLUME = 0.08  # 8% of original volume (ducked under narration)

# ── Captions ────────────────────────────────────────────────────
WHISPER_MODEL = "base"  # tiny/base/small/medium/large
CAPTION_CHARS_PER_LINE = 35
CAPTION_LINES_MAX = 2

# ── YouTube ─────────────────────────────────────────────────────
YOUTUBE_CLIENT_SECRET = os.getenv("YOUTUBE_CLIENT_SECRET_FILE", "client_secret.json")
YOUTUBE_SCOPES = ["https://www.googleapis.com/auth/youtube.upload"]
YOUTUBE_CATEGORY = "22"  # People & Blogs
YOUTUBE_PRIVACY = "public"  # public / unlisted / private

# ── Instagram ───────────────────────────────────────────────────
INSTAGRAM_USERNAME = os.getenv("INSTAGRAM_USERNAME", "")
INSTAGRAM_PASSWORD = os.getenv("INSTAGRAM_PASSWORD", "")

# ── Scheduling ──────────────────────────────────────────────────
POSTING_SCHEDULE = "daily"  # daily / hourly / custom_cron
POSTING_TIME = "08:00"  # HH:MM format
POST_TITLE_PREFIX = "💡 Daily Motivation"
