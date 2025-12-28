import sounddevice as sd
import numpy as np
import time

def print_sound_level(indata, frames, time, status):
    if status:
        print(status)
    volume_norm = np.linalg.norm(indata)*10
    print(f"|{'#' * int(volume_norm)}")

print("Recording audio input levels (Ctrl+C to stop)...")
print("Please speak into your microphone...")
try:
    with sd.InputStream(callback=print_sound_level):
        while True:
            time.sleep(0.1)
except KeyboardInterrupt:
    print("\nStopped.")
except Exception as e:
    print(f"Error: {e}")
