# ============================================================
# JARVIS OS - Main Entry Point
# The Orchestrator - Connecting All Modules
# ============================================================

"""
Main entry point for JARVIS OS.

This file:
1. Initializes all engines (Brain, Memory, Vision, Voice)
2. Starts the GUI
3. Manages the main interaction loop
4. Handles threading for background tasks
"""

import sys
import os

# Suppress Qt platform warnings on Windows (multi-monitor DPI issues)
os.environ['QT_LOGGING_RULES'] = '*.warning=false;qt.qpa.window=false'

# Add project directory to path
sys.path.insert(0, os.path.dirname(os.path.abspath(__file__)))

from PyQt6.QtWidgets import QApplication
from PyQt6.QtCore import QThread, pyqtSignal, QTimer, QObject, qInstallMessageHandler, QtMsgType
import logging
import keyboard  # Global hotkey support

# Custom Qt message handler to suppress UpdateLayeredWindowIndirect warnings
def qt_message_handler(mode, context, message):
    """Custom Qt message handler that suppresses certain Windows-specific warnings"""
    # Suppress known benign Windows multi-monitor warnings
    if 'UpdateLayeredWindowIndirect' in message:
        return  # Silently ignore this warning
    if 'ptDst' in message and 'failed' in message:
        return  # Ignore position-related failures
    
    # Log other messages appropriately
    if mode == QtMsgType.QtWarningMsg:
        logging.debug(f"Qt Warning: {message}")
    elif mode == QtMsgType.QtCriticalMsg:
        logging.error(f"Qt Critical: {message}")
    elif mode == QtMsgType.QtFatalMsg:
        logging.critical(f"Qt Fatal: {message}")
    # Ignore info and debug messages

# Install the custom message handler
qInstallMessageHandler(qt_message_handler)

from config import DEBUG_MODE
from floating_overlay import OverlayManager  # Floating PTT overlays

# Setup logging
logging.basicConfig(
    level=logging.DEBUG if DEBUG_MODE else logging.INFO,
    format='%(asctime)s - %(name)s - %(levelname)s - %(message)s'
)
logger = logging.getLogger("JARVIS")


# ============================================================
# HOTKEY SIGNAL BRIDGE
# ============================================================

class HotkeySignalBridge(QObject):
    """
    Bridge to safely emit signals from keyboard thread to Qt main thread.
    
    Keyboard library callbacks run in a separate thread, but PyQt UI 
    operations must be done in the main thread. This bridge uses 
    Qt signals to safely communicate between threads.
    """
    
    # Signals for PTT (Win+J)
    ptt_pressed = pyqtSignal()
    ptt_released = pyqtSignal()
    
    # Signal for text input toggle (Win+Y)
    text_input_toggle = pyqtSignal()
    
    # Signal for window restore (Win+Shift+J)
    window_restore = pyqtSignal()
    
    def __init__(self, parent=None):
        super().__init__(parent)


# ============================================================
# WORKER THREADS
# ============================================================

class BrainWorker(QThread):
    """
    Background worker for Brain processing
    
    Handles:
    - Memory retrieval
    - Vision capture (if needed)
    - Gemini API calls
    - Function execution
    """
    
    # Signals
    response_ready = pyqtSignal(str)  # text response
    function_executed = pyqtSignal(str, str, str)  # name, result, status
    processing_started = pyqtSignal()
    processing_done = pyqtSignal()
    error_occurred = pyqtSignal(str)
    
    def __init__(self, parent=None):
        super().__init__(parent)
        
        self.query = ""
        self.use_vision = False
        self._running = False
    
    def process(self, query: str, use_vision: bool = False):
        """Queue a query for processing"""
        self.query = query
        self.use_vision = use_vision
        
        if not self._running:
            self.start()
    
    def run(self):
        """Process the query"""
        self._running = True
        self.processing_started.emit()
        
        try:
            # Import here to avoid circular imports
            from brain_engine import get_brain
            from memory_engine import get_memory, check_and_store
            from vision_engine import capture_screen, detect_vision_trigger
            from skills_library import execute_skill
            from tools_config import get_tools_definition
            
            brain = get_brain(get_tools_definition())
            memory = get_memory()
            
            # Check for memory store trigger
            check_and_store(self.query)
            
            # Get memory context
            memory_context = memory.retrieve(self.query)
            
            # Check for vision trigger
            image_data = None
            if self.use_vision or detect_vision_trigger(self.query):
                logger.info("Vision mode activated")
                image_data = capture_screen()
            
            # Call Brain
            result = brain.ask(
                user_input=self.query,
                image_data=image_data,
                memory_context=memory_context
            )
            
            if not result["success"]:
                self.error_occurred.emit(result.get("error", "Unknown error"))
                return
            
            # Handle function calls
            if result["function_calls"]:
                for fc in result["function_calls"]:
                    func_name = fc["name"]
                    func_args = fc["args"]
                    
                    logger.info(f"Executing function: {func_name}")
                    
                    # Execute skill
                    skill_result = execute_skill(func_name, func_args)
                    
                    # Report result
                    status = skill_result.get("status", "UNKNOWN")
                    message = skill_result.get("message", str(skill_result))
                    
                    self.function_executed.emit(func_name, message, status)
                    
                    # Add result to brain for continuation
                    brain.add_function_result(func_name, skill_result)
                
                # Get verbal response after function execution
                continuation = brain.continue_after_function()
                if continuation["success"] and continuation["response_text"]:
                    self.response_ready.emit(continuation["response_text"])
            
            # Handle direct text response
            elif result["response_text"]:
                self.response_ready.emit(result["response_text"])
        
        except Exception as e:
            logger.error(f"Brain worker error: {e}")
            self.error_occurred.emit(str(e))
        
        finally:
            self._running = False
            self.processing_done.emit()


class VoiceWorker(QThread):
    """
    Background worker for Voice processing
    
    Handles:
    - Stand-by mode: Continuous listening with VAD
    - PTT mode: Record only while button is held
    - TTS playback
    """
    
    # Signals
    speech_detected = pyqtSignal()
    transcription_ready = pyqtSignal(str)
    speaking_started = pyqtSignal()
    speaking_done = pyqtSignal()
    listening_started = pyqtSignal()
    listening_stopped = pyqtSignal()
    waveform_updated = pyqtSignal(object)  # audio chunk for visualization
    error_occurred = pyqtSignal(str)
    
    def __init__(self, parent=None):
        super().__init__(parent)
        
        self._is_listening = False
        self._stop_requested = False
        self._speak_queue = []
        
        # PTT mode
        self._mode = "standby"  # "standby" or "ptt"
        self._ptt_recording = False
        self._ptt_audio_chunks = []
        self._stop_speaking = False  # Flag to interrupt TTS
    
    def set_mode(self, mode: str):
        """Set voice mode: 'standby' or 'ptt'"""
        self._mode = mode
        logger.info(f"Voice mode set to: {mode}")
    
    def start_listening(self):
        """Start continuous listening (stand-by mode)"""
        self._is_listening = True
        self._stop_requested = False
        
        if not self.isRunning():
            self.start()
    
    def stop_listening(self):
        """Stop listening"""
        self._is_listening = False
    
    def start_ptt(self):
        """Start PTT recording (called on button press)"""
        self._ptt_recording = True
        self._ptt_audio_chunks = []
        self.listening_started.emit()
        logger.info("PTT recording started")
    
    def stop_ptt(self):
        """Stop PTT recording and transcribe (called on button release)"""
        self._ptt_recording = False
        logger.info("PTT recording stopped")
    
    def stop_speaking(self):
        """Stop TTS playback immediately"""
        self._speak_queue.clear()
        self._stop_speaking = True
        logger.info("TTS interrupted")
    
    def speak(self, text: str):
        """Queue text for speaking"""
        self._stop_speaking = False
        self._speak_queue.append(text)
    
    def run(self):
        """Main voice loop"""
        try:
            from voice_engine import get_voice
            import sounddevice as sd
            import numpy as np
            
            voice = get_voice()
            
            while not self._stop_requested:
                # Handle TTS queue first
                while self._speak_queue:
                    text = self._speak_queue.pop(0)
                    self.speaking_started.emit()
                    voice.speak(text, blocking=True)
                    self.speaking_done.emit()
                
                # Handle PTT mode
                if self._mode == "ptt":
                    if self._ptt_recording:
                        # Use InputStream for more reliable recording
                        try:
                            with sd.InputStream(samplerate=16000, channels=1, dtype='float32', blocksize=1600) as stream:
                                while self._ptt_recording:
                                    chunk, overflowed = stream.read(1600)
                                    chunk_flat = chunk.flatten()
                                    self._ptt_audio_chunks.append(chunk_flat)
                                    # Update waveform visualization
                                    self.waveform_updated.emit(chunk_flat)
                        except Exception as e:
                            logger.debug(f"PTT record error: {e}")
                    elif self._ptt_audio_chunks:
                        # Button was released, process accumulated audio
                        logger.info(f"PTT processing {len(self._ptt_audio_chunks)} chunks")
                        
                        audio = np.concatenate(self._ptt_audio_chunks)
                        self._ptt_audio_chunks = []
                        
                        self.listening_stopped.emit()
                        
                        if len(audio) > 0:
                            logger.info(f"PTT audio length: {len(audio)} samples ({len(audio)/16000:.2f}s)")
                            # Skip energy check for PTT - user explicitly pressed the button
                            text = voice.stt.transcribe_numpy(audio, skip_energy_check=True)
                            if text:
                                logger.info(f"PTT transcribed: {text}")
                                self.transcription_ready.emit(text)
                            else:
                                logger.warning("PTT transcription returned None")
                    else:
                        self.msleep(50)
                
                # Handle Stand-by mode
                elif self._mode == "standby" and self._is_listening:
                    self.listening_started.emit()
                    
                    # Record until silence
                    audio = voice.record_until_silence(
                        max_duration=15.0,
                        silence_threshold=0.5,
                        on_speech_start=lambda: self.speech_detected.emit()
                    )
                    
                    if audio is not None and len(audio) > 0:
                        # Transcribe
                        text = voice.stt.transcribe_numpy(audio)
                        if text:
                            self.transcription_ready.emit(text)
                    
                    self.listening_stopped.emit()
                else:
                    self.msleep(100)  # Small delay when not listening
        
        except Exception as e:
            logger.error(f"Voice worker error: {e}")
            self.error_occurred.emit(str(e))


# ============================================================
# JARVIS CONTROLLER
# ============================================================

class JarvisController:
    """
    Main controller that connects all components
    """
    
    def __init__(self, window):
        """
        Initialize controller
        
        Args:
            window: JarvisWindow instance
        """
        self.window = window
        
        # Workers
        self.brain_worker = BrainWorker()
        self.voice_worker = VoiceWorker()
        
        # Floating overlay manager for PTT mode
        self.overlay = OverlayManager()
        
        # Hotkey signal bridge (for thread-safe UI updates)
        self.hotkey_bridge = HotkeySignalBridge()
        
        # Connect signals
        self._connect_signals()
        
        # State
        self.is_listening = False
        self._global_hotkey_active = False  # Track global hotkey state
        self._current_response_text = ""  # For subtitle display
        
        # Setup global hotkey (Win+J for PTT)
        self._setup_global_hotkey()
        
        logger.info("JarvisController initialized")
    
    def _setup_global_hotkey(self):
        """Setup global PTT hotkey (Win+J) and text input (Win+Y) - works even when minimized"""
        try:
            # Connect bridge signals to handlers (these run in main thread)
            self.hotkey_bridge.ptt_pressed.connect(self._handle_ptt_press)
            self.hotkey_bridge.ptt_released.connect(self._handle_ptt_release)
            self.hotkey_bridge.text_input_toggle.connect(self._handle_text_input_toggle)
            self.hotkey_bridge.window_restore.connect(self._handle_window_restore)
            
            # Win+J to start PTT recording
            keyboard.on_press_key('j', self._on_global_ptt_press, suppress=False)
            keyboard.on_release_key('j', self._on_global_ptt_release, suppress=False)
            
            # Win+Y to toggle text input popup
            keyboard.on_press_key('y', self._on_global_text_input, suppress=False)
            
            # Win+Shift+J to restore window
            keyboard.add_hotkey('win+shift+j', self._on_window_restore, suppress=False)
            
            logger.info("Global hotkeys registered: Win+J (PTT), Win+Y (Text Input), Win+Shift+J (Restore)")
        except Exception as e:
            logger.error(f"Failed to setup global hotkey: {e}")
    
    def _on_global_ptt_press(self, event):
        """Handle Win+J press - emit signal to main thread"""
        if keyboard.is_pressed('win') and not keyboard.is_pressed('shift'):
            if not self._global_hotkey_active:
                self.hotkey_bridge.ptt_pressed.emit()
    
    def _on_global_ptt_release(self, event):
        """Handle Win+J release - emit signal to main thread"""
        if self._global_hotkey_active:
            self.hotkey_bridge.ptt_released.emit()
    
    def _on_global_text_input(self, event):
        """Handle Win+Y press - emit signal to main thread"""
        if keyboard.is_pressed('win'):
            self.hotkey_bridge.text_input_toggle.emit()
    
    def _on_window_restore(self):
        """Handle Win+Shift+J - emit signal to main thread"""
        self.hotkey_bridge.window_restore.emit()
    
    def _handle_ptt_press(self):
        """Handle PTT press in main thread"""
        if not self._global_hotkey_active:
            self._global_hotkey_active = True
            logger.info("Global PTT activated (Win+J)")
            
            # Switch to PTT mode if not already
            if self.window.get_voice_mode() != "ptt":
                self.window.mode_button.setChecked(True)
            
            # Show floating overlay with spectrum
            self.overlay.show_listening()
            
            # Start recording
            self.voice_worker.start_ptt()
            self.window.update_status("Recording (Win+J)...")
            self.window.set_reactor_state("listening")
    
    def _handle_ptt_release(self):
        """Handle PTT release in main thread"""
        if self._global_hotkey_active:
            self._global_hotkey_active = False
            logger.info("Global PTT released")
            
            # Hide listening overlay, show thinking popup
            self.overlay.hide_listening()
            
            # Small delay then show thinking
            QTimer.singleShot(400, lambda: self.overlay.show_thinking("Processing"))
            
            # Stop recording and process
            self.voice_worker.stop_ptt()
            self.window.update_status("Processing...")
            self.window.set_reactor_state("processing")
    
    def _handle_text_input_toggle(self):
        """Handle text input toggle in main thread"""
        logger.info("Text input popup toggled (Win+Y)")
        self.overlay.toggle_text_input()
    
    def _handle_window_restore(self):
        """Handle window restore in main thread"""
        logger.info("Restoring window (Win+Shift+J)")
        self.window.showNormal()
        self.window.activateWindow()
        self.window.raise_()
    
    def _on_text_submitted(self, text: str):
        """Handle text submitted from floating text input"""
        logger.info(f"Text input submitted: {text[:50]}...")
        
        # Show thinking popup
        self.overlay.show_thinking("Processing")
        
        # Update main window status
        self.window.update_status("Processing text input...")
        self.window.set_reactor_state("processing")
        
        # Process through brain (same as voice input)
        self.brain_worker.process(text)
    
    def _connect_signals(self):
        """Connect all signals"""
        # Brain worker signals
        self.brain_worker.processing_started.connect(self._on_processing_started)
        self.brain_worker.processing_done.connect(self._on_processing_done)
        self.brain_worker.response_ready.connect(self._on_response_ready)
        self.brain_worker.function_executed.connect(self._on_function_executed)
        self.brain_worker.error_occurred.connect(self._on_error)
        
        # Voice worker signals
        self.voice_worker.listening_started.connect(self._on_listening_started)
        self.voice_worker.listening_stopped.connect(self._on_listening_stopped)
        self.voice_worker.speech_detected.connect(self._on_speech_detected)
        self.voice_worker.transcription_ready.connect(self._on_transcription_ready)
        self.voice_worker.speaking_started.connect(self._on_speaking_started)
        self.voice_worker.speaking_done.connect(self._on_speaking_done)
        self.voice_worker.waveform_updated.connect(self._on_waveform_updated)
        self.voice_worker.error_occurred.connect(self._on_error)
        
        # Floating text input signal
        text_input = self.overlay.get_text_input_popup()
        text_input.text_submitted.connect(self._on_text_submitted)
        
        # GUI signals - Mode toggle
        self.window.mode_button.toggled.connect(self._on_mode_changed)
        
        # GUI signals - Mic button (different behavior for each mode)
        self.window.mic_button.pressed.connect(self._on_mic_pressed)
        self.window.mic_button.released.connect(self._on_mic_released)
        
        # GUI signals - Stop button
        self.window.stop_button.clicked.connect(self._on_stop_clicked)
        self.window.stop_requested.connect(self._on_stop_clicked)
        
        # GUI signals - Text chat input
        self.window.chat_submitted.connect(self._on_chat_submitted)
    
    def _on_mode_changed(self, is_ptt: bool):
        """Handle mode toggle"""
        if is_ptt:
            self.voice_worker.set_mode("ptt")
            self.voice_worker.stop_listening()
            self.window.update_status("PTT Mode")
            self.window.add_chat("jarvis", "Mode Push-to-Talk aktif. Tekan dan tahan tombol mic untuk bicara.")
        else:
            self.voice_worker.set_mode("standby")
            self.voice_worker.start_listening()
            self.window.update_status("Stand-by Mode")
            self.window.add_chat("jarvis", "Mode Stand-by aktif. Saya akan terus mendengarkan.")
    
    def _on_mic_pressed(self):
        """Handle mic button press"""
        if self.window.get_voice_mode() == "ptt":
            # PTT mode: start recording
            self.voice_worker.start_ptt()
            self.window.update_status("Recording...")
            self.window.set_reactor_state("listening")
        else:
            # Stand-by mode: toggle listening
            pass  # handled by released
    
    def _on_mic_released(self):
        """Handle mic button release"""
        if self.window.get_voice_mode() == "ptt":
            # PTT mode: stop recording and transcribe
            self.voice_worker.stop_ptt()
            self.window.update_status("Processing...")
            self.window.set_reactor_state("processing")
        else:
            # Stand-by mode: toggle listening
            self.toggle_listening()
    
    def _on_stop_clicked(self):
        """Handle stop button click or Esc key"""
        self.voice_worker.stop_speaking()
        self.window.update_status("Stopped")
        self.window.set_reactor_state("idle")
        self.window.add_chat("jarvis", "[TTS dihentikan]")
        
        # Hide all overlays
        self.overlay.hide_all()
    
    def _on_chat_submitted(self, text: str):
        """Handle text chat input submission"""
        if not text.strip():
            return
        
        # Store mute state for this request
        self._mute_tts_for_response = self.window.is_tts_muted()
        
        # Process with brain (don't add to chat again, already done in GUI)
        self.brain_worker.process(text)
    
    def start(self):
        """Start JARVIS"""
        logger.info("Starting JARVIS...")
        
        self.window.update_status("Ready")
        self.window.set_reactor_state("idle")
        self.window.add_chat("jarvis", "Selamat datang, Boss. Saya JARVIS, siap membantu.")
        
        # Greeting TTS
        self.voice_worker.speak("Selamat datang Boss, saya JARVIS, siap membantu.")
        
        # Start voice worker thread (will respect current mode)
        if not self.voice_worker.isRunning():
            self.voice_worker.start()
        
        # Default: stand-by mode
        self.voice_worker.start_listening()
    
    def toggle_listening(self):
        """Toggle voice listening (stand-by mode only)"""
        if self.is_listening:
            self.stop_listening()
        else:
            self.start_listening()
    
    def start_listening(self):
        """Start listening for voice input"""
        self.is_listening = True
        self.voice_worker.start_listening()
        self.window.mic_button.setChecked(True)
    
    def stop_listening(self):
        """Stop listening for voice input"""
        self.is_listening = False
        self.voice_worker.stop_listening()
        self.window.mic_button.setChecked(False)
        self.window.update_status("Ready")
        self.window.set_reactor_state("idle")
    
    def process_input(self, text: str):
        """Process user input"""
        if not text or not text.strip():
            return
        
        # Add to chat
        self.window.add_chat("user", text)
        
        # Process with brain
        self.brain_worker.process(text)
    
    # === Signal handlers ===
    
    def _on_processing_started(self):
        """Brain started processing"""
        self.window.update_status("Processing")
        self.window.set_reactor_state("processing")
        self.window.update_process("thinking")
        
        # Update overlay if visible
        self.overlay.show_thinking("Thinking")
    
    def _on_processing_done(self):
        """Brain finished processing"""
        self.window.update_status("Ready")
        self.window.set_reactor_state("idle")
        self.window.update_process("idle")
        
        # Hide thinking overlay
        self.overlay.hide_thinking()
        
        # Force focus when done
        self.window.force_focus()
        
        # Refresh reminders in case one was added
        self.window.refresh_reminders()
    
    def _on_response_ready(self, text: str):
        """Got response from brain"""
        self.window.add_chat("jarvis", text)
        self._current_response_text = text  # Store for subtitle
        
        # Speak response (unless muted for text chat)
        if not getattr(self, '_mute_tts_for_response', False):
            self.voice_worker.speak(text)
        else:
            # Reset mute flag after use
            self._mute_tts_for_response = False
    
    def _on_function_executed(self, name: str, result: str, status: str):
        """Function was executed"""
        card_type = "success" if status == "SUCCESS" else "error"
        self.window.add_evidence(name, result, card_type)
        self.window.update_process("executing")
        
        # Update overlay to show executing
        self.overlay.show_executing(f"Executing: {name}")
    
    def _on_error(self, error: str):
        """Error occurred"""
        self.window.update_status("Error")
        self.window.set_reactor_state("error")
        self.window.add_evidence("Error", error, "error")
        logger.error(f"Error: {error}")
    
    def _on_listening_started(self):
        """Started listening"""
        self.window.update_status("Listening")
        self.window.set_reactor_state("listening")
        self.window.update_process("listening")
    
    def _on_listening_stopped(self):
        """Stopped listening"""
        if self.is_listening:
            self.window.update_status("Ready")
            self.window.set_reactor_state("idle")
    
    def _on_speech_detected(self):
        """Speech was detected"""
        self.window.update_status("Detecting...")
        self.window.update_process("transcribing")
    
    def _on_transcription_ready(self, text: str):
        """Transcription is ready"""
        logger.info(f"Transcribed: {text}")
        self.process_input(text)
    
    def _on_speaking_started(self):
        """TTS started speaking"""
        self.window.update_status("Speaking")
        self.window.update_process("speaking")
        
        # Show speaking overlay with subtitle
        subtitle = getattr(self, '_current_response_text', '')
        self.overlay.show_speaking(subtitle)
    
    def _on_speaking_done(self):
        """TTS finished speaking"""
        self.window.update_status("Ready")
        self.window.update_waveform(None, False)  # Stop waveform
        self.window.update_process("idle")
        
        # Hide speaking overlay
        self.overlay.hide_speaking()
    
    def _on_waveform_updated(self, audio_chunk):
        """Update waveform with audio data"""
        self.window.update_waveform(audio_chunk, True)
        
        # Also update overlay spectrum if visible
        self.overlay.update_audio(audio_chunk)


# ============================================================
# MAIN FUNCTION
# ============================================================

def main():
    """Main entry point"""
    print("""
    ╔══════════════════════════════════════════════════════════╗
    ║                                                          ║
    ║           ██╗ █████╗ ██████╗ ██╗   ██╗██╗███████╗        ║
    ║           ██║██╔══██╗██╔══██╗██║   ██║██║██╔════╝        ║
    ║           ██║███████║██████╔╝██║   ██║██║███████╗        ║
    ║      ██   ██║██╔══██║██╔══██╗╚██╗ ██╔╝██║╚════██║        ║
    ║      ╚█████╔╝██║  ██║██║  ██║ ╚████╔╝ ██║███████║        ║
    ║       ╚════╝ ╚═╝  ╚═╝╚═╝  ╚═╝  ╚═══╝  ╚═╝╚══════╝        ║
    ║                                                          ║
    ║           Just A Rather Very Intelligent System          ║
    ║                    The Anomaly Edition                   ║
    ║                                                          ║
    ╚══════════════════════════════════════════════════════════╝
    """)
    
    logger.info("=" * 50)
    logger.info("JARVIS OS Starting...")
    logger.info("=" * 50)
    
    # Create Qt application
    app = QApplication(sys.argv)
    app.setApplicationName("JARVIS OS")
    
    # Create window
    from gui_interface import JarvisWindow
    window = JarvisWindow()
    
    # Create controller
    controller = JarvisController(window)
    
    # Cleanup on exit
    def cleanup():
        keyboard.unhook_all()
        controller.overlay.hide_all()
    
    app.aboutToQuit.connect(cleanup)
    
    # Show window
    window.show()
    
    # Start JARVIS after brief delay (for GUI to render)
    QTimer.singleShot(500, controller.start)
    
    # Run event loop
    logger.info("Entering main event loop...")
    sys.exit(app.exec())


if __name__ == "__main__":
    main()
