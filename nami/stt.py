try:
    from faster_whisper import WhisperModel
    FASTER_WHISPER_AVAILABLE = True
except ImportError:
    FASTER_WHISPER_AVAILABLE = False
    print("Warning: faster-whisper not found. STT will be disabled.", flush=True)

import os
import numpy as np

class Transcriber:
    """Handles Speech-to-Text using faster-whisper."""
    def __init__(self, model_size="small", compute_type="int8"):
        self.model = None
        if not FASTER_WHISPER_AVAILABLE:
            print("STT disabled: faster-whisper library is missing.", flush=True)
            return

        print(f"Loading faster-whisper model '{model_size}'...", flush=True)
        try:
             # Run on CPU by default for broad compatibility, or "cuda" if available (but user asked for robustness, CPU is safer default for mac unless M1/M2 checks are added, let's stick to standard CPU for now or 'auto')
             # On Mac M-series, "cpu" with int8 is best for faster-whisper usually unless coreml support is explicitly set up.
            self.model = WhisperModel(model_size, device="cpu", compute_type=compute_type)
            print("Model loaded.", flush=True)
        except Exception as e:
            print(f"Error loading model: {e}", flush=True)


    def transcribe(self, audio_data):
        """
        Transcribes the given audio data (numpy array).
        """
        if not self.model:
            return "Error: STT model not loaded."
        
        try:
            # Check if input is a numpy array (raw audio data)
            if isinstance(audio_data, np.ndarray):
                # Ensure float32 for faster-whisper
                if audio_data.dtype != np.float32:
                    audio_data = audio_data.astype(np.float32) / 32768.0

            segments, info = self.model.transcribe(audio_data, beam_size=5, language="en")
            
            text = " ".join([segment.text for segment in segments]).strip()
            return text
        except Exception as e:
            print(f"Transcription error: {e}", flush=True)
            return ""
