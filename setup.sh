#!/usr/bin/env bash
set -euo pipefail

echo "=== AI Video Studio Setup ==="
echo ""

# Check architecture
if [[ $(uname -m) != "arm64" ]]; then
    echo "⚠️  You're not on Apple Silicon. Video encoding will be slower."
    echo "   Consider using 'libx264' codec instead of 'h264_videotoolbox' in config.py"
    echo ""
fi

# Check Homebrew
if ! command -v brew &>/dev/null; then
    echo "Installing Homebrew..."
    /bin/bash -c "$(curl -fsSL https://raw.githubusercontent.com/Homebrew/install/HEAD/install.sh)"
fi

# Install FFmpeg
if ! command -v ffmpeg &>/dev/null; then
    echo "Installing FFmpeg..."
    brew install ffmpeg
fi

# Install Ollama
if ! command -v ollama &>/dev/null; then
    echo "Installing Ollama..."
    brew install ollama
fi

# Pull default model
echo "Pulling Llama 3.2 (2-3 GB download)..."
ollama pull llama3.2
echo ""

# Python virtual environment
if [ ! -d ".venv/bin/pip" ]; then
    echo "Creating virtual environment..."
    python3 -m venv .venv
fi
source .venv/bin/activate
echo "Installing Python dependencies..."
pip install -r requirements.txt

# Assets
echo "Setting up assets..."
mkdir -p assets/music
if [ ! -f "assets/Montserrat-Bold.ttf" ]; then
    echo "Downloading Montserrat fonts..."
    curl -sL "https://github.com/google/fonts/raw/main/ofl/montserrat/Montserrat%5Bwght%5D.ttf" \
        -o "assets/Montserrat-Bold.ttf" 2>/dev/null || true
    cp assets/Montserrat-Bold.ttf assets/Montserrat-SemiBold.ttf 2>/dev/null || true
    cp assets/Montserrat-Bold.ttf assets/Montserrat-Medium.ttf 2>/dev/null || true
fi

# .env
if [ ! -f ".env" ]; then
    cp .env.example .env
    echo ""
    echo "=== NEXT STEPS ==="
    echo "1. Edit .env and add your Pexels API key (free: https://www.pexels.com/api/)"
    echo "2. Add background music .mp3 files to assets/music/ (optional)"
    echo "3. Run: python main.py"
else
    echo ""
    echo "=== Setup complete! ==="
    echo "Run: python main.py"
fi
