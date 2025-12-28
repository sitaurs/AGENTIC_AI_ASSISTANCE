# ============================================================
# JARVIS OS - Voice Engine
# Ears & Mouth - STT (Groq) + TTS (Edge-TTS)
# ============================================================

"""
Features:
- STT: Groq Whisper Large V3 (super fast)
- VAD: Silero VAD for speech detection
- TTS: Edge-TTS with Indonesian Neural Voice
- Key Rotation for Groq API
"""

import os
import asyncio
import tempfile
import wave
import io
from itertools import cycle
from typing import Optional, Callable
import logging
import threading
import queue

# Audio libraries
import numpy as np
import sounddevice as sd
import soundfile as sf

# Groq for STT
from groq import Groq

# Edge TTS
import edge_tts

from config import (
    GROQ_KEYS,
    GROQ_STT_MODEL,
    TTS_VOICE,
    TTS_RATE,
    TTS_VOLUME,
    VAD_THRESHOLD,
    VAD_MIN_SILENCE_MS,
    VAD_SPEECH_PAD_MS,
    DEBUG_MODE
)

# Setup logging
logging.basicConfig(
    level=logging.DEBUG if DEBUG_MODE else logging.INFO,
    format='%(asctime)s - %(name)s - %(levelname)s - %(message)s'
)
logger = logging.getLogger("VoiceEngine")


# ============================================================
# Speech-to-Text (STT) Engine
# ============================================================

class STTEngine:
    """
    Speech-to-Text Engine using Groq Whisper
    
    Features:
    - Super fast transcription via Groq LPU
    - Key rotation for load balancing
    - Support for file and audio data input
    """
    
    def __init__(self):
        """Initialize STT Engine"""
        self.key_cycle = cycle(GROQ_KEYS)
        self.model = GROQ_STT_MODEL
        self.sample_rate = 16000
        
        logger.info(f"STTEngine initialized with {len(GROQ_KEYS)} API keys")
        logger.info(f"Model: {self.model}")
    
    def _get_next_key(self) -> str:
        """Get next API key in rotation"""
        return next(self.key_cycle)
    
    def transcribe_file(self, audio_path: str, language: str = "id") -> Optional[str]:
        """
        Transcribe audio file to text
        
        Args:
            audio_path: Path to audio file
            language: Language code (default: "id" for Indonesian)
            
        Returns:
            Transcribed text or None if failed
        """
        if not os.path.exists(audio_path):
            logger.error(f"Audio file not found: {audio_path}")
            return None
        
        max_retries = len(GROQ_KEYS)
        
        for attempt in range(max_retries):
            try:
                client = Groq(api_key=self._get_next_key())
                
                with open(audio_path, "rb") as audio_file:
                    transcription = client.audio.transcriptions.create(
                        model=self.model,
                        file=audio_file,
                        language=language,
                        response_format="text"
                    )
                
                text = transcription.strip() if isinstance(transcription, str) else transcription.text.strip()
                logger.info(f"🎤 Transcribed: {text[:50]}...")
                return text
                
            except Exception as e:
                error_str = str(e).lower()
                if "429" in str(e) or "rate" in error_str:
                    logger.warning(f"Groq key exhausted, rotating... (attempt {attempt + 1})")
                    continue
                elif "timeout" in error_str or "connection" in error_str or "10054" in str(e):
                    logger.warning(f"Groq connection error, retrying... (attempt {attempt + 1})")
                    import time
                    time.sleep(1)  # Brief pause before retry
                    continue
                else:
                    logger.error(f"Transcription error: {e}")
                    return None
        
        logger.error("All Groq API keys exhausted")
        return None
    
    def transcribe_bytes(self, audio_bytes: bytes, language: str = "id") -> Optional[str]:
        """
        Transcribe audio bytes to text
        
        Args:
            audio_bytes: Audio data in bytes (WAV format)
            language: Language code
            
        Returns:
            Transcribed text or None if failed
        """
        # Save to temp file
        with tempfile.NamedTemporaryFile(suffix=".wav", delete=False) as f:
            f.write(audio_bytes)
            temp_path = f.name
        
        try:
            result = self.transcribe_file(temp_path, language)
            return result
        finally:
            # Clean up temp file
            try:
                os.unlink(temp_path)
            except:
                pass
    
    def transcribe_numpy(self, audio_data: np.ndarray, sample_rate: int = 16000, language: str = "id", skip_energy_check: bool = False) -> Optional[str]:
        """
        Transcribe numpy audio array to text
        
        Args:
            audio_data: Numpy array of audio samples
            sample_rate: Sample rate of audio
            language: Language code
            skip_energy_check: If True, skip energy threshold check (for PTT mode)
            
        Returns:
            Transcribed text or None if failed
        """
        # Check minimum duration (0.5 seconds)
        min_samples = int(sample_rate * 0.5)
        if len(audio_data) < min_samples:
            logger.debug("Audio too short, skipping transcription")
            return None
        
        # Check minimum energy (avoid sending silence/noise) - skip for PTT
        if not skip_energy_check:
            energy = np.sqrt(np.mean(audio_data ** 2))
            # Very low threshold - 0.0001 to accommodate quiet speakers
            if energy < 0.0001:
                logger.debug(f"Audio energy too low ({energy:.6f}), skipping transcription")
                return None
        
        # Convert to WAV bytes
        buffer = io.BytesIO()
        sf.write(buffer, audio_data, sample_rate, format='WAV')
        buffer.seek(0)
        
        text = self.transcribe_bytes(buffer.read(), language)
        
        # Filter known Whisper hallucinations
        if text:
            text = self._filter_hallucinations(text)
        
        return text
    
    def _filter_hallucinations(self, text: str) -> Optional[str]:
        """
        Filter out known Whisper hallucination phrases
        
        Whisper tends to hallucinate these when audio is unclear
        """
        # Common hallucination phrases (case-insensitive)
        hallucinations = [
            "terima kasih",
            "thank you",
            "thanks for watching",
            "subscribe",
            "like and subscribe",
            "see you next time",
            "sampai jumpa",
            "selamat tinggal",
            "bye bye",
            "goodbye",
        ]
        
        text_lower = text.lower().strip()
        
        # If the entire transcription is just a hallucination phrase, reject it
        for phrase in hallucinations:
            if text_lower == phrase or text_lower == phrase + ".":
                logger.warning(f"Filtered hallucination: '{text}'")
                return None
        
        return text


# ============================================================
# Text-to-Speech (TTS) Engine
# ============================================================

class TTSEngine:
    """
    Text-to-Speech Engine using Edge-TTS
    
    Features:
    - Free, high-quality neural voices
    - Indonesian language support
    - Async playback (non-blocking)
    """
    
    def __init__(self):
        """Initialize TTS Engine"""
        self.voice = TTS_VOICE
        self.rate = TTS_RATE
        self.volume = TTS_VOLUME
        
        # Playback queue
        self.playback_queue = queue.Queue()
        self.is_speaking = False
        
        logger.info(f"TTSEngine initialized with voice: {self.voice}")
    
    async def _synthesize(self, text: str, output_path: str) -> bool:
        """
        Synthesize text to audio file
        
        Args:
            text: Text to synthesize
            output_path: Path to save audio file
            
        Returns:
            True if successful
        """
        try:
            communicate = edge_tts.Communicate(
                text,
                voice=self.voice,
                rate=self.rate,
                volume=self.volume
            )
            await communicate.save(output_path)
            return True
        except Exception as e:
            logger.error(f"TTS synthesis error: {e}")
            return False
    
    def synthesize_sync(self, text: str, output_path: str) -> bool:
        """
        Synchronous wrapper for synthesis
        
        Args:
            text: Text to synthesize
            output_path: Path to save audio file
            
        Returns:
            True if successful
        """
        try:
            return asyncio.run(self._synthesize(text, output_path))
        except RuntimeError:
            # If event loop already running, use thread
            loop = asyncio.new_event_loop()
            asyncio.set_event_loop(loop)
            try:
                return loop.run_until_complete(self._synthesize(text, output_path))
            finally:
                loop.close()
    
    def speak(self, text: str, blocking: bool = True) -> bool:
        """
        Speak text aloud
        
        Args:
            text: Text to speak
            blocking: If True, wait for playback to complete
            
        Returns:
            True if successful
        """
        if not text or not text.strip():
            return False
        
        # Create temp file for audio
        with tempfile.NamedTemporaryFile(suffix=".mp3", delete=False) as f:
            temp_path = f.name
        
        try:
            # Synthesize
            if not self.synthesize_sync(text, temp_path):
                return False
            
            # Play audio
            self.is_speaking = True
            logger.info(f"🔊 Speaking: {text[:50]}...")
            
            # Use sounddevice to play
            data, samplerate = sf.read(temp_path)
            
            if blocking:
                sd.play(data, samplerate)
                sd.wait()
            else:
                sd.play(data, samplerate)
            
            self.is_speaking = False
            return True
            
        except Exception as e:
            logger.error(f"TTS playback error: {e}")
            self.is_speaking = False
            return False
        finally:
            # Clean up temp file
            try:
                if not blocking:
                    # Delay cleanup for non-blocking
                    threading.Timer(30, lambda: os.unlink(temp_path) if os.path.exists(temp_path) else None).start()
                else:
                    os.unlink(temp_path)
            except:
                pass
    
    def stop(self):
        """Stop current playback"""
        try:
            sd.stop()
            self.is_speaking = False
        except:
            pass


# ============================================================
# Voice Activity Detection (VAD)
# ============================================================

class VADEngine:
    """
    Voice Activity Detection using Silero VAD
    
    Detects when user starts and stops speaking
    """
    
    def __init__(self):
        """Initialize VAD Engine"""
        self.threshold = VAD_THRESHOLD
        self.min_silence_ms = VAD_MIN_SILENCE_MS
        self.speech_pad_ms = VAD_SPEECH_PAD_MS
        self.sample_rate = 16000
        
        # Load Silero VAD model
        self.model = None
        self._load_model()
    
    def _load_model(self):
        """Load Silero VAD model"""
        try:
            import torch
            
            model, utils = torch.hub.load(
                repo_or_dir='snakers4/silero-vad',
                model='silero_vad',
                force_reload=False,
                onnx=False
            )
            
            self.model = model
            self.get_speech_timestamps, _, self.read_audio, *_ = utils
            
            logger.info("Silero VAD model loaded")
            
        except Exception as e:
            logger.warning(f"Failed to load Silero VAD: {e}")
            logger.warning("VAD will use simple energy-based detection")
            self.model = None
    
    def detect_speech(self, audio_data: np.ndarray) -> bool:
        """
        Detect if audio contains speech
        
        Args:
            audio_data: Audio samples (numpy array)
            
        Returns:
            True if speech detected
        """
        if self.model is not None:
            try:
                import torch
                
                # Convert to tensor
                if audio_data.dtype != np.float32:
                    audio_data = audio_data.astype(np.float32)
                
                # Normalize if needed
                if np.abs(audio_data).max() > 1:
                    audio_data = audio_data / 32768.0
                
                tensor = torch.from_numpy(audio_data)
                
                # Get speech probability
                speech_prob = self.model(tensor, self.sample_rate).item()
                
                return speech_prob > self.threshold
                
            except Exception as e:
                logger.debug(f"VAD detection error: {e}")
        
        # Fallback: simple energy-based detection
        energy = np.sqrt(np.mean(audio_data ** 2))
        return energy > 0.01
    
    def get_speech_segments(self, audio_data: np.ndarray) -> list:
        """
        Get speech segments from audio
        
        Args:
            audio_data: Audio samples
            
        Returns:
            List of (start, end) tuples in samples
        """
        if self.model is not None:
            try:
                import torch
                
                if audio_data.dtype != np.float32:
                    audio_data = audio_data.astype(np.float32)
                
                if np.abs(audio_data).max() > 1:
                    audio_data = audio_data / 32768.0
                
                tensor = torch.from_numpy(audio_data)
                
                timestamps = self.get_speech_timestamps(
                    tensor,
                    self.model,
                    sampling_rate=self.sample_rate,
                    threshold=self.threshold,
                    min_silence_duration_ms=self.min_silence_ms,
                    speech_pad_ms=self.speech_pad_ms
                )
                
                return [(t['start'], t['end']) for t in timestamps]
                
            except Exception as e:
                logger.debug(f"VAD segment detection error: {e}")
        
        return []


# ============================================================
# Combined Voice Engine
# ============================================================

class VoiceEngine:
    """
    Combined Voice Engine for JARVIS
    
    Integrates STT, TTS, and VAD for full voice interaction
    """
    
    def __init__(self):
        """Initialize Voice Engine"""
        self.stt = STTEngine()
        self.tts = TTSEngine()
        self.vad = VADEngine()
        
        # Recording settings
        self.sample_rate = 16000
        self.channels = 1
        
        # State
        self.is_listening = False
        self.is_recording = False
        
        logger.info("VoiceEngine initialized")
    
    def record_audio(self, duration: float = 5.0) -> Optional[np.ndarray]:
        """
        Record audio for specified duration
        
        Args:
            duration: Recording duration in seconds
            
        Returns:
            Audio data as numpy array
        """
        try:
            logger.info(f"🎙️ Recording for {duration}s...")
            
            audio = sd.rec(
                int(duration * self.sample_rate),
                samplerate=self.sample_rate,
                channels=self.channels,
                dtype='float32'
            )
            sd.wait()
            
            return audio.flatten()
            
        except Exception as e:
            logger.error(f"Recording error: {e}")
            return None
    
    def record_until_silence(
        self,
        max_duration: float = 30.0,
        silence_threshold: float = 0.5,
        on_speech_start: Callable = None,
        on_speech_end: Callable = None
    ) -> Optional[np.ndarray]:
        """
        Record audio until silence detected
        
        Args:
            max_duration: Maximum recording duration
            silence_threshold: Seconds of silence to stop
            on_speech_start: Callback when speech starts
            on_speech_end: Callback when speech ends
            
        Returns:
            Audio data as numpy array
        """
        chunk_size = 512  # Required by Silero VAD at 16k
        # chunk_size = int(self.sample_rate * 0.1)  # OLD: 100ms chunks
        max_chunks = int(max_duration * 10)
        
        chunks = []
        silence_chunks = 0
        silence_limit = int(silence_threshold * 10)
        speech_started = False
        
        try:
            self.is_recording = True
            
            with sd.InputStream(
                samplerate=self.sample_rate,
                channels=self.channels,
                dtype='float32'
            ) as stream:
                
                for _ in range(max_chunks):
                    if not self.is_recording:
                        break
                    
                    chunk, _ = stream.read(chunk_size)
                    chunk = chunk.flatten()
                    
                    # Detect speech
                    has_speech = self.vad.detect_speech(chunk)
                    
                    if has_speech:
                        if not speech_started:
                            speech_started = True
                            if on_speech_start:
                                on_speech_start()
                        
                        silence_chunks = 0
                        chunks.append(chunk)
                    else:
                        if speech_started:
                            silence_chunks += 1
                            chunks.append(chunk)  # Keep some silence
                            
                            if silence_chunks >= silence_limit:
                                if on_speech_end:
                                    on_speech_end()
                                break
            
            self.is_recording = False
            
            if chunks:
                return np.concatenate(chunks)
            return None
            
        except Exception as e:
            logger.error(f"Recording error: {e}")
            self.is_recording = False
            return None
    
    def stop_recording(self):
        """Stop current recording"""
        self.is_recording = False
    
    def listen_and_transcribe(self, duration: float = 5.0) -> Optional[str]:
        """
        Record and transcribe audio
        
        Args:
            duration: Recording duration
            
        Returns:
            Transcribed text
        """
        audio = self.record_audio(duration)
        if audio is not None:
            return self.stt.transcribe_numpy(audio)
        return None
    
    def speak(self, text: str, blocking: bool = True) -> bool:
        """
        Speak text aloud
        
        Args:
            text: Text to speak
            blocking: Wait for completion
            
        Returns:
            True if successful
        """
        return self.tts.speak(text, blocking)
    
    def stop_speaking(self):
        """Stop current speech"""
        self.tts.stop()


# ============================================================
# Singleton instances
# ============================================================

_voice_instance: Optional[VoiceEngine] = None
_stt_instance: Optional[STTEngine] = None
_tts_instance: Optional[TTSEngine] = None

def get_voice() -> VoiceEngine:
    """Get or create singleton VoiceEngine instance"""
    global _voice_instance
    if _voice_instance is None:
        _voice_instance = VoiceEngine()
    return _voice_instance

def get_stt() -> STTEngine:
    """Get or create singleton STTEngine instance"""
    global _stt_instance
    if _stt_instance is None:
        _stt_instance = STTEngine()
    return _stt_instance

def get_tts() -> TTSEngine:
    """Get or create singleton TTSEngine instance"""
    global _tts_instance
    if _tts_instance is None:
        _tts_instance = TTSEngine()
    return _tts_instance


# ============================================================
# Test function
# ============================================================

def test_voice():
    """Test Voice Engine"""
    print("=" * 50)
    print("Testing Voice Engine")
    print("=" * 50)
    
    voice = get_voice()
    
    # Test TTS
    print("\n🔊 Testing TTS...")
    voice.speak("Halo Boss, saya JARVIS, siap membantu Anda.")
    
    # Test recording
    print("\n🎙️ Testing recording (3 seconds)...")
    audio = voice.record_audio(3.0)
    if audio is not None:
        print(f"  Recorded {len(audio)} samples")
        
        # Test STT
        print("\n🎤 Testing STT...")
        text = voice.stt.transcribe_numpy(audio)
        if text:
            print(f"  Transcribed: {text}")
        else:
            print("  No transcription (might be silent)")
    
    print("\n✅ Voice Engine test complete!")


if __name__ == "__main__":
    test_voice()
