# 🎙️ Nami Assistant

[![Python](https://img.shields.io/badge/Python-3.10+-blue.svg)](https://www.python.org/)
[![macOS](https://img.shields.io/badge/macOS-Apple%20Silicon-black.svg)](https://www.apple.com/macos/)
[![License](https://img.shields.io/badge/License-MIT-green.svg)](LICENSE)
[![Node.js](https://img.shields.io/badge/Node.js-18+-brightgreen.svg)](https://nodejs.org/)

**A local-first voice assistant for macOS that enables hands-free desktop automation, web interaction, and code authoring.**

Nami Assistant bridges voice input with system-level actions using a modular, multi-service architecture designed for extensibility and low latency.

---

## 📋 Table of Contents

- [Features](#-features)
- [Architecture](#️-architecture)
- [Installation](#️-installation)
- [Configuration](#-configuration)
- [Usage](#-usage)
- [Project Structure](#-project-structure)
- [Troubleshooting](#-troubleshooting)
- [Contributing](#-contributing)
- [License](#-license)
- [Acknowledgments](#-acknowledgments)

---

## ✨ Features

### 🗣️ Voice Interaction

- **Wake word detection** using Picovoice Porcupine ("Hey Nami")
- **Offline speech-to-text** powered by faster-whisper
- **Natural text-to-speech** responses
- **Intelligent request routing** into General Chat, Desktop Action, or Coding tasks

### 🖥️ Desktop Automation

- **Voice-controlled application** launch and termination
- **Mouse and keyboard automation** using OCR-assisted on-screen text detection
- **Native macOS command execution**

### 🌐 Web Automation

- **Dual browser modes:** headless and GUI
- **Page navigation, element interaction,** and content extraction
- **Browser automation** via Playwright and pywebview

### 💻 VS Code Integration

- **Voice-driven code generation** and editing
- **File creation and modification** via voice commands
- **Secure local WebSocket bridge** between assistant and VS Code extension

---

## 🏗️ Architecture

Nami Assistant operates as a distributed local system composed of specialized services, each responsible for a single concern.

| Component | Port | Responsibility |
|-----------|------|----------------|
| **Orchestrator** (`main.py`) | — | Central coordinator for audio I/O and routing |
| **Desktop Server** | 9100 | Desktop automation and OCR processing |
| **Browser Server** | 9200 | Web automation via Playwright |
| **Bridge Server** | 3000 | WebSocket bridge for VS Code integration |
| **MCP Server** | 9000 | Model Context Protocol tool execution |
| **UI Server** | 8000 | React frontend rendered in a native window |

This architecture enables independent scaling, easier debugging, and clean separation between perception, reasoning, and execution layers.

---

## 🛠️ Installation

### Prerequisites

- **macOS** (Apple Silicon recommended)
- **Python 3.10+**
- **Node.js** and npm
- **Homebrew**

### Quick Start

1. **Clone the repository:**
   ```bash
   git clone https://github.com/jaiprakash-k/NAMI_ASSISTANT.git
   cd NAMI_ASSISTANT
   ```

2. **Create and activate a virtual environment:**
   ```bash
   python -m venv venv
   source venv/bin/activate
   ```

3. **Install Python dependencies:**
   ```bash
   pip install -r requirements.txt
   ```

4. **Install system dependencies:**
   ```bash
   brew install portaudio
   ```

5. **Configure environment variables:**
   ```bash
   cp .env.example .env
   # Edit .env with the required API keys
   ```

6. **Build the frontend:**
   ```bash
   cd frontend
   npm install
   npm run build
   cd ..
   ```

---

## 🔑 Configuration

Add the following to your `.env` file:

```bash
# Required API Keys
PORCUPINE_ACCESS_KEY=your_picovoice_access_key  # From Picovoice Console
GEMINI_API_KEY=your_gemini_api_key              # Required for request routing and reasoning

# Optional
OLLAMA_HOST=http://localhost:11434              # For local LLaMA model integration
```

### Getting API Keys

- **Porcupine Access Key:** Sign up at [Picovoice Console](https://console.picovoice.ai/)
- **Gemini API Key:** Obtain from [Google AI Studio](https://makersuite.google.com/app/apikey)

---

## 🚀 Usage

### Start Nami

```bash
./run_nami.sh
```

This script automatically:
- ✅ Starts all background servers
- ✅ Launches the desktop UI
- ✅ Initializes wake word detection and audio pipelines

### Example Voice Commands

#### 🖥️ Application Control
```
"Open Visual Studio Code"
"Close Safari"
```

#### 🌐 Web Browsing
```
"Search for Python tutorials on Google"
"Open YouTube"
```

#### ⌨️ Text Input
```
"Type 'Hello World' here"
"Click on the submit button"
```

#### 💻 VS Code
```
"Create a new Python file called main.py"
"Write a function to calculate Fibonacci numbers"
```

---

## 📁 Project Structure

```
NAMI_ASSISTANT/
├── main.py                 # Main orchestrator
├── run_nami.sh            # Startup script
├── requirements.txt       # Python dependencies
├── .env.example          # Environment template
├── servers/
│   ├── desktop_server.py # Desktop automation
│   ├── browser_server.py # Web automation
│   ├── bridge_server.py  # VS Code bridge
│   └── mcp_server.py     # MCP tool execution
├── frontend/             # React UI
│   ├── package.json
│   └── src/
├── models/               # AI models and configs
├── utils/                # Helper functions
└── vscode-extension/     # VS Code extension
```

---

## 🐛 Troubleshooting

### Port Conflicts

If you encounter "Address already in use":

```bash
# Find the process using the port
lsof -i :9100

# Kill the process
kill -9 <PID>
```

### Microphone Access

Ensure your terminal has microphone permission:

1. Go to **System Settings → Privacy & Security → Microphone**
2. Enable access for **Terminal**

### Audio Input Diagnostics

Test your audio devices:

```bash
python -c "import sounddevice as sd; print(sd.query_devices())"
```

### WebSocket Warnings

If you see WebSocket-related warnings:

```bash
pip install "uvicorn[standard]"
```

### Wake Word Not Responding

1. Check microphone permissions
2. Verify `PORCUPINE_ACCESS_KEY` in `.env`
3. Test with: `python -c "import pvporcupine; print('Porcupine OK')"`

### VS Code Extension Not Connecting

1. Ensure Bridge Server is running on port 3000
2. Check VS Code extension is installed and enabled
3. Restart VS Code

---

## 🤝 Contributing

Contributions are welcome! Please follow these steps:

1. Fork the repository
2. Create a feature branch (`git checkout -b feature/amazing-feature`)
3. Commit your changes (`git commit -m 'Add amazing feature'`)
4. Push to the branch (`git push origin feature/amazing-feature`)
5. Open a Pull Request

**Note:** Please open an issue to discuss major changes before submitting a pull request.

---

## 📝 License

This project is licensed under the **MIT License**. See the [LICENSE](LICENSE) file for details.

---

## 🙏 Acknowledgments

Special thanks to the following projects that made Nami Assistant possible:

- [**faster-whisper**](https://github.com/guillaumekln/faster-whisper) - Speech recognition
- [**Picovoice Porcupine**](https://picovoice.ai/platform/porcupine/) - Wake word detection
- [**Playwright**](https://playwright.dev/) - Browser automation
- [**PyAutoGUI**](https://pyautogui.readthedocs.io/) - Desktop control
- [**Google Gemini**](https://ai.google.dev/) - AI reasoning and routing

---

## 👤 Author

**Made with ❤️ by [Jaiprakash](https://github.com/jaiprakash-k)**

---

## 🌟 Star History

If you find Nami Assistant helpful, please consider giving it a ⭐ on GitHub!

---

## 🔗 Links

- [Report Bug](https://github.com/jaiprakash-k/NAMI_ASSISTANT/issues)
- [Request Feature](https://github.com/jaiprakash-k/NAMI_ASSISTANT/issues)
- [Discussions](https://github.com/jaiprakash-k/NAMI_ASSISTANT/discussions)

---

**Privacy First:** All processing happens locally on your machine. No voice data is sent to external servers except for optional cloud AI features.
