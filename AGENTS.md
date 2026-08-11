# AI Video Studio — Agent Context

## Project structure
```
aivid/
├── main.py              # Entry point: run, schedule, upload
├── config.py            # All settings (video, paths, APIs)
├── script_generator.py  # Local LLM via Ollama → script
├── tts_generator.py     # Edge-TTS → narration MP3
├── stock_fetcher.py     # Pexels API → stock video clips
├── renderer.py          # MoviePy + FFmpeg → Ken Burns + captions + text
├── uploader.py          # YouTube Data API + Instagrapi
├── setup.sh             # One-command setup (brew, pip, models)
├── requirements.txt
├── .env                 # API keys (Pexels, YouTube, Instagram)
└── output/              # Generated videos
```

## Key decisions
- **Apple Silicon**: Uses `h264_videotoolbox` hardware encoder for fast exports
- **Free TTS**: Edge-TTS (Microsoft's neural voices, no API key)
- **Local LLM**: Ollama with Llama 3.2 (fully offline, no API costs)
- **Stock footage**: Pexels free API (200 req/hr, 20K/month)
- **Text rendering**: PIL for higher quality than MoviePy defaults
- **Ken Burns**: Smooth zoom + crop animation on stock footage
- **Captions**: Phrase-level with semi-transparent background

## Commands
```bash
python main.py                          # random topic, no publish
python main.py --topic "discipline"     # specific topic
python main.py --schedule               # daily at 08:00
python main.py --topic "success" --publish   # create + upload
python main.py --upload output/video.mp4     # upload existing
```

## First-time setup
```bash
brew install ollama ffmpeg
ollama pull llama3.2
pip install -r requirements.txt
# Edit .env with Pexels API key
```

## Quality improvements to consider
- [x] Replace with SRT/ASS subtitles for word-level caption highlighting
- [ ] Add FLUX/Stable Diffusion for AI-generated images instead of stock
- [ ] Add more transition types (slide, wipe, fade-to-black)
- [ ] Add intro/outro bumper clips
- [ ] Multi-voice narration (different speakers for different segments)
