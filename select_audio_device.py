"""
Audio Device Selector for JARVIS OS
Run this to list all audio input devices and test them.
"""
import sounddevice as sd
import numpy as np
import time

def list_devices():
    """List all audio devices"""
    print("\n" + "=" * 60)
    print("AVAILABLE AUDIO DEVICES")
    print("=" * 60)
    
    devices = sd.query_devices()
    
    print("\n📥 INPUT DEVICES (Microphones):")
    print("-" * 40)
    for i, dev in enumerate(devices):
        if dev['max_input_channels'] > 0:
            default_mark = " ⭐ DEFAULT" if i == sd.default.device[0] else ""
            print(f"  [{i}] {dev['name']}{default_mark}")
            print(f"       Channels: {dev['max_input_channels']}, Sample Rate: {dev['default_samplerate']}")
    
    print("\n📤 OUTPUT DEVICES (Speakers):")
    print("-" * 40)
    for i, dev in enumerate(devices):
        if dev['max_output_channels'] > 0:
            default_mark = " ⭐ DEFAULT" if i == sd.default.device[1] else ""
            print(f"  [{i}] {dev['name']}{default_mark}")

def test_device(device_id: int = None, duration: float = 5.0):
    """Test a specific input device"""
    device_name = "DEFAULT" if device_id is None else sd.query_devices(device_id)['name']
    
    print(f"\n🎤 Testing device: {device_name}")
    print(f"   Recording for {duration} seconds...")
    print("   Speak now!\n")
    
    # Visual level meter
    def callback(indata, frames, time, status):
        if status:
            print(f"Status: {status}")
        volume = np.linalg.norm(indata) * 10
        bar = "█" * int(volume * 20)
        print(f"\r   Level: |{bar:<40}| {volume:.4f}", end="", flush=True)
    
    try:
        with sd.InputStream(device=device_id, channels=1, samplerate=16000, 
                           callback=callback, blocksize=1600):
            time.sleep(duration)
        print("\n")
        return True
    except Exception as e:
        print(f"\n   ❌ Error: {e}")
        return False

def main():
    print("\n" + "🔊 " * 20)
    print("    JARVIS OS - AUDIO DEVICE SELECTOR")
    print("🔊 " * 20)
    
    list_devices()
    
    print("\n" + "=" * 60)
    print("DEVICE TESTING")
    print("=" * 60)
    
    # Test default device
    print("\n1. Testing DEFAULT input device...")
    test_device(None, 3.0)
    
    # Ask user to select device
    print("\n" + "-" * 40)
    try:
        device_id = input("Enter device ID to test (or 'q' to quit): ").strip()
        if device_id.lower() == 'q':
            return
        
        device_id = int(device_id)
        test_device(device_id, 5.0)
        
        # Save to config
        save = input("\nUse this device for JARVIS? (y/n): ").strip().lower()
        if save == 'y':
            print(f"\n✅ Add this line to config.py:")
            print(f'   AUDIO_INPUT_DEVICE = {device_id}  # {sd.query_devices(device_id)["name"]}')
            
    except ValueError:
        print("Invalid input")
    except KeyboardInterrupt:
        print("\nCancelled")

if __name__ == "__main__":
    main()
