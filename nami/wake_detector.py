import os
import pvporcupine
import struct
import numpy as np

class WakeWordDetector:
    """Detects wake word using Porcupine."""
    def __init__(self, access_key, keyword_path):
        self.access_key = access_key
        self.keyword_path = keyword_path
        self.porcupine = None
        self.use_fallback = False
        
        try:
            if os.path.exists(keyword_path):
                self.porcupine = pvporcupine.create(
                    access_key=access_key,
                    keyword_paths=[keyword_path]
                )
            else:
                 # Try to use default keyword if custom one missing, or fail
                 print(f"Custom keyword file not found at {keyword_path}. Trying default 'porcupine'...")
                 self.porcupine = pvporcupine.create(access_key=access_key, keywords=['porcupine'])
                 
        except Exception as e:
            print(f"Porcupine init failed: {e}. Switching to energy-based fallback.")
            self.use_fallback = True

    def process(self, frame):
        """
        Process a frame of audio.
        frame: numpy array of int16
        Returns: True if wake word detected, False otherwise.
        """
        if self.use_fallback:
             # Simple RMS energy fallback
             rms = np.sqrt(np.mean(frame.astype(float)**2))
             # Threshold is arbitrary, adjust based on mic sensitivity
             return rms > 2000 
        else:
            if self.porcupine:
                result = self.porcupine.process(frame)
                return result >= 0
        return False

    def close(self):
        if self.porcupine:
            self.porcupine.delete()

    @property
    def frame_length(self):
        if self.porcupine:
            return self.porcupine.frame_length
        return 512 # Fallback/Standard
