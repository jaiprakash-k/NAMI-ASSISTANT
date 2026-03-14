#!/bin/bash
echo "Installing Dependencies..."

# Check for Homebrew
if ! command -v brew &> /dev/null; then
    echo "Homebrew not found. Please install Homebrew first."
    exit 1
fi

echo "Installing system dependencies..."
brew install portaudio

echo "Installing Python dependencies..."
# Install everything except PyAudio first
grep -v "PyAudio" requirements.txt > requirements_no_pyaudio.txt
./venv/bin/pip install -r requirements_no_pyaudio.txt

echo "Installing PyAudio with custom flags..."
# Explicitly install PyAudio using Homebrew paths
CFLAGS="-I/opt/homebrew/opt/portaudio/include" \
LDFLAGS="-L/opt/homebrew/opt/portaudio/lib" \
./venv/bin/pip install pyaudio --no-cache-dir

echo "Cleaning up..."
rm requirements_no_pyaudio.txt

echo "Done! You can now run: python main.py"
