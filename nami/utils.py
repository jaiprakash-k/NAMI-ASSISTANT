import queue
import wave
import numpy as np
import sounddevice as sd
import soundfile as sf
import webrtcvad
import time

class AudioRecorder:
    """Handles audio input from microphone."""
    def __init__(self, sample_rate=16000, frame_duration_ms=30):
        self.sample_rate = sample_rate
        self.frame_duration_ms = frame_duration_ms
        self.frame_size = int(sample_rate * frame_duration_ms / 1000)
        self.q = queue.Queue()
        self.stream = None

    def callback(self, indata, frames, time, status):
        """Callback for sounddevice."""
        if status:
            print(status, flush=True)
        self.q.put(indata.copy().flatten())

    def start(self, frame_size=None):
        """Starts the audio stream."""
        if self.stream is not None:
             self.stop()
        
        blocksize = frame_size if frame_size else self.frame_size
        self.stream = sd.InputStream(
            samplerate=self.sample_rate,
            channels=1,
            dtype='int16',
            callback=self.callback,
            blocksize=blocksize
        )
        self.stream.start()

    def stop(self):
        """Stops the audio stream."""
        if self.stream:
            try:
                self.stream.stop()
                self.stream.close()
            except Exception as e:
                print(f"Error closing stream: {e}")
            finally:
                self.stream = None
                time.sleep(0.1) # Allow OS to release resource

    def read(self):
        """Reads a frame from the queue."""
        return self.q.get()

class VADWrapper:
    """Wraps WebRTC VAD."""
    def __init__(self, aggressiveness=2, sample_rate=16000):
        self.vad = webrtcvad.Vad(aggressiveness)
        self.sample_rate = sample_rate

    def is_speech(self, frame):
        """Returns True if frame is speech."""
        return self.vad.is_speech(frame, self.sample_rate)

def save_wav(filename, audio_data, sample_rate=16000):
    """Saves audio data to a WAV file."""
    sf.write(filename, audio_data, sample_rate)
