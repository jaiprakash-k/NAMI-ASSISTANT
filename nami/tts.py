import pyttsx3
import sys

# Initialize engine once
try:
    _engine = pyttsx3.init()
    # Optional: Configure voice/rate here if needed
    # voices = _engine.getProperty('voices')
    # _engine.setProperty('voice', voices[0].id) # Default voice
    _engine.setProperty('rate', 175) # Slightly faster than default
except Exception as e:
    print(f"[TTS] Initialization Failed: {e}")
    _engine = None

def speak(text: str) -> None:
    """
    Synthesizes and plays the given text using pyttsx3.
    Blocks until playback is finish.
    """
    if not text or not text.strip():
        return

    if not _engine:
        print("[TTS] Engine not initialized. Cannot speak.")
        return

    try:
        print(f"[TTS] Speaking: {text}")
        _engine.say(text)
        _engine.runAndWait()
    except Exception as e:
        print(f"[TTS] Error speaking: {e}")
        # pyttsx3 can be finicky with event loops, sometimes re-init helps?
        # But usually runAndWait is blocking and fine on macOS.

if __name__ == "__main__":
    print("Testing local TTS...")
    speak("This is a test using local p y t t s x 3 engine.")
