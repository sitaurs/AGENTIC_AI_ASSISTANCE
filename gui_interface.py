# ============================================================
# JARVIS OS - GUI Interface
# The Face - Marvel HUD Style with PyQt6
# ============================================================

"""
Features:
- Frameless translucent window
- Neon Cyan Marvel HUD aesthetic
- Arc Reactor animation (center)
- Evidence Deck (right panel)
- Running Text Log (bottom)
- Status Indicators
- Force Focus mechanism
"""

import sys
import math
from typing import Optional, List, Dict
from datetime import datetime

from PyQt6.QtWidgets import (
    QApplication, QMainWindow, QWidget, QVBoxLayout, QHBoxLayout,
    QLabel, QTextEdit, QPushButton, QFrame, QScrollArea,
    QGraphicsDropShadowEffect, QSizePolicy, QListWidget, QLineEdit, QCheckBox
)
from PyQt6.QtCore import (
    Qt, QTimer, QPropertyAnimation, QEasingCurve, 
    pyqtSignal, QThread, QPoint, QRectF
)
from PyQt6.QtGui import (
    QFont, QColor, QPainter, QPen, QBrush, 
    QRadialGradient, QLinearGradient, QPainterPath,
    QFontDatabase, QMouseEvent
)

from config import (
    WINDOW_WIDTH, WINDOW_HEIGHT,
    COLOR_BACKGROUND, COLOR_PRIMARY, COLOR_SECONDARY,
    COLOR_ERROR, COLOR_SUCCESS, COLOR_TEXT, COLOR_TEXT_DIM,
    FONT_FAMILY, FONT_SIZE_NORMAL, FONT_SIZE_LARGE, FONT_SIZE_SMALL,
    DEBUG_MODE
)


# ============================================================
# STYLESHEET (QSS)
# ============================================================

STYLESHEET = f"""
/* Main Window */
QMainWindow {{
    background: transparent;
}}

QWidget#centralWidget {{
    background-color: rgba(18, 18, 18, 220);
    border: 2px solid {COLOR_PRIMARY};
    border-radius: 15px;
}}

/* Labels */
QLabel {{
    color: {COLOR_TEXT};
    font-family: {FONT_FAMILY};
}}

QLabel#titleLabel {{
    font-size: 24px;
    font-weight: bold;
    color: {COLOR_PRIMARY};
    padding: 10px;
}}

QLabel#statusLabel {{
    font-size: 14px;
    color: {COLOR_SECONDARY};
    padding: 5px;
}}

/* Text Areas */
QTextEdit {{
    background-color: rgba(0, 0, 0, 100);
    color: {COLOR_TEXT};
    border: 1px solid {COLOR_SECONDARY};
    border-radius: 8px;
    font-family: {FONT_FAMILY};
    font-size: {FONT_SIZE_NORMAL}px;
    padding: 10px;
}}

QTextEdit#chatLog {{
    border: 1px solid {COLOR_PRIMARY};
}}

/* Buttons */
QPushButton {{
    background-color: rgba(0, 255, 255, 30);
    color: {COLOR_PRIMARY};
    border: 2px solid {COLOR_PRIMARY};
    border-radius: 8px;
    padding: 10px 20px;
    font-family: {FONT_FAMILY};
    font-size: 14px;
    font-weight: bold;
}}

QPushButton:hover {{
    background-color: rgba(0, 255, 255, 80);
}}

QPushButton:pressed {{
    background-color: rgba(0, 255, 255, 120);
    border: 2px solid {COLOR_SUCCESS};
}}

QPushButton#micButton {{
    border-radius: 30px;
    width: 60px;
    height: 60px;
    font-size: 24px;
}}

QPushButton#micButton:checked {{
    background-color: rgba(255, 51, 51, 80);
    border-color: {COLOR_ERROR};
}}

/* Scroll Bars */
QScrollBar:vertical {{
    background: rgba(0, 0, 0, 50);
    width: 8px;
    border-radius: 4px;
}}

QScrollBar::handle:vertical {{
    background: {COLOR_SECONDARY};
    border-radius: 4px;
}}

QScrollBar::add-line:vertical, QScrollBar::sub-line:vertical {{
    height: 0px;
}}

/* Evidence Card */
QFrame#evidenceCard {{
    background-color: rgba(0, 168, 255, 30);
    border: 1px solid {COLOR_SECONDARY};
    border-radius: 10px;
    padding: 10px;
}}

QFrame#evidenceCard:hover {{
    border: 2px solid {COLOR_PRIMARY};
}}

/* Status Panel */
QFrame#statusPanel {{
    background-color: rgba(0, 0, 0, 100);
    border: 1px solid {COLOR_SECONDARY};
    border-radius: 10px;
}}
"""


# ============================================================
# AUDIO WAVEFORM WIDGET
# ============================================================

class WaveformWidget(QWidget):
    """
    Audio Waveform Visualizer
    
    Displays real-time audio levels as animated bars.
    Works for both microphone input and TTS output.
    """
    
    def __init__(self, num_bars: int = 20, parent=None):
        super().__init__(parent)
        
        self.num_bars = num_bars
        self.bar_values = [0.0] * num_bars
        self.target_values = [0.0] * num_bars
        
        self.setMinimumHeight(30)
        self.setMaximumHeight(50)
        
        # Colors
        self.bar_color = QColor(COLOR_PRIMARY)
        self.bar_color_active = QColor(COLOR_SUCCESS)
        
        # Animation
        self.timer = QTimer(self)
        self.timer.timeout.connect(self._animate)
        self.timer.start(30)  # ~33 FPS
        
        # State
        self.is_active = False
    
    def set_active(self, active: bool):
        """Set active state (changes color)"""
        self.is_active = active
    
    def update_levels(self, audio_data):
        """
        Update waveform from audio data
        
        Args:
            audio_data: numpy array or list of audio samples
        """
        import numpy as np
        
        if audio_data is None or len(audio_data) == 0:
            self.target_values = [0.0] * self.num_bars
            return
        
        # Convert to numpy if needed
        if not isinstance(audio_data, np.ndarray):
            audio_data = np.array(audio_data)
        
        # Get absolute values
        audio_data = np.abs(audio_data)
        
        # Divide into segments
        chunk_size = max(1, len(audio_data) // self.num_bars)
        
        for i in range(self.num_bars):
            start = i * chunk_size
            end = min(start + chunk_size, len(audio_data))
            if start < len(audio_data):
                # Get RMS of segment
                segment = audio_data[start:end]
                level = np.sqrt(np.mean(segment ** 2))
                # Normalize and amplify
                self.target_values[i] = min(1.0, level * 10)
            else:
                self.target_values[i] = 0.0
    
    def set_random_animation(self, active: bool):
        """Show random animation (for visual feedback when no real audio)"""
        import random
        if active:
            self.target_values = [random.uniform(0.2, 0.8) for _ in range(self.num_bars)]
        else:
            self.target_values = [0.0] * self.num_bars
    
    def _animate(self):
        """Smooth animation between current and target values"""
        smoothing = 0.3
        for i in range(self.num_bars):
            self.bar_values[i] += (self.target_values[i] - self.bar_values[i]) * smoothing
        self.update()
    
    def paintEvent(self, event):
        """Draw the waveform bars"""
        painter = QPainter(self)
        painter.setRenderHint(QPainter.RenderHint.Antialiasing)
        
        width = self.width()
        height = self.height()
        
        bar_width = (width - (self.num_bars - 1) * 2) / self.num_bars
        
        # Choose color
        color = self.bar_color_active if self.is_active else self.bar_color
        
        for i, value in enumerate(self.bar_values):
            x = i * (bar_width + 2)
            bar_height = max(2, value * height)
            y = (height - bar_height) / 2
            
            # Gradient effect
            gradient = QLinearGradient(x, y, x, y + bar_height)
            gradient.setColorAt(0, QColor(color.red(), color.green(), color.blue(), 200))
            gradient.setColorAt(0.5, color)
            gradient.setColorAt(1, QColor(color.red(), color.green(), color.blue(), 200))
            
            painter.setBrush(gradient)
            painter.setPen(Qt.PenStyle.NoPen)
            painter.drawRoundedRect(int(x), int(y), int(bar_width), int(bar_height), 2, 2)


# ============================================================
# ARC REACTOR WIDGET
# ============================================================

class ArcReactorWidget(QWidget):
    """
    Animated Arc Reactor (Iron Man style)
    
    Shows different states:
    - Idle: Slow pulse
    - Listening: Fast pulse
    - Processing: Rotating rings
    - Error: Red glow
    """
    
    def __init__(self, parent=None):
        super().__init__(parent)
        
        self.setMinimumSize(150, 150)
        self.setMaximumSize(150, 150)
        
        # State
        self.state = "idle"  # idle, listening, processing, error
        self.rotation = 0
        self.pulse = 0
        self.pulse_direction = 1
        
        # Colors
        self.primary_color = QColor(COLOR_PRIMARY)
        self.secondary_color = QColor(COLOR_SECONDARY)
        self.error_color = QColor(COLOR_ERROR)
        
        # Animation timer
        self.timer = QTimer(self)
        self.timer.timeout.connect(self._animate)
        self.timer.start(30)  # ~33 FPS
    
    def set_state(self, state: str):
        """Set reactor state"""
        self.state = state
        self.update()
    
    def _animate(self):
        """Animation tick"""
        # Rotation
        if self.state == "processing":
            self.rotation = (self.rotation + 3) % 360
        else:
            self.rotation = (self.rotation + 0.5) % 360
        
        # Pulse
        self.pulse += 0.05 * self.pulse_direction
        if self.pulse > 1:
            self.pulse_direction = -1
        elif self.pulse < 0:
            self.pulse_direction = 1
        
        self.update()
    
    def paintEvent(self, event):
        """Draw the Arc Reactor"""
        painter = QPainter(self)
        painter.setRenderHint(QPainter.RenderHint.Antialiasing)
        
        center = self.rect().center()
        radius = min(self.width(), self.height()) // 2 - 5
        
        # Choose color based on state
        if self.state == "error":
            main_color = self.error_color
        elif self.state == "listening":
            main_color = self.primary_color
        else:
            main_color = self.secondary_color
        
        # Glow effect (outer)
        glow_radius = radius + 10 * self.pulse
        gradient = QRadialGradient(center.x(), center.y(), glow_radius)
        gradient.setColorAt(0, QColor(main_color.red(), main_color.green(), main_color.blue(), 100))
        gradient.setColorAt(1, QColor(0, 0, 0, 0))
        painter.setBrush(gradient)
        painter.setPen(Qt.PenStyle.NoPen)
        painter.drawEllipse(center, int(glow_radius), int(glow_radius))
        
        # Outer ring
        pen = QPen(main_color, 3)
        painter.setPen(pen)
        painter.setBrush(Qt.BrushStyle.NoBrush)
        painter.drawEllipse(center, radius, radius)
        
        # Middle rotating segments
        painter.save()
        painter.translate(center)
        painter.rotate(self.rotation)
        
        segment_pen = QPen(main_color, 2)
        painter.setPen(segment_pen)
        
        for i in range(8):
            angle = i * 45
            painter.save()
            painter.rotate(angle)
            painter.drawLine(int(radius * 0.6), 0, int(radius * 0.85), 0)
            painter.restore()
        
        painter.restore()
        
        # Inner ring
        inner_radius = int(radius * 0.5)
        painter.setPen(QPen(main_color, 2))
        painter.drawEllipse(center, inner_radius, inner_radius)
        
        # Core glow
        core_radius = int(radius * 0.3)
        core_gradient = QRadialGradient(center.x(), center.y(), core_radius)
        core_brightness = int(150 + 105 * self.pulse)
        core_gradient.setColorAt(0, QColor(main_color.red(), main_color.green(), main_color.blue(), core_brightness))
        core_gradient.setColorAt(1, QColor(main_color.red(), main_color.green(), main_color.blue(), 50))
        painter.setBrush(core_gradient)
        painter.setPen(Qt.PenStyle.NoPen)
        painter.drawEllipse(center, core_radius, core_radius)


# ============================================================
# EVIDENCE CARD WIDGET
# ============================================================

class EvidenceCard(QFrame):
    """
    Evidence Card for showing action results
    
    Similar to notification cards showing:
    - Icon (success/error/info)
    - Title
    - Details
    - Timestamp
    """
    
    def __init__(self, title: str, details: str, card_type: str = "info", parent=None):
        super().__init__(parent)
        
        self.setObjectName("evidenceCard")
        self.setMinimumWidth(280)
        self.setMaximumWidth(320)
        
        layout = QVBoxLayout(self)
        layout.setSpacing(5)
        
        # Type indicator colors
        type_colors = {
            "success": COLOR_SUCCESS,
            "error": COLOR_ERROR,
            "info": COLOR_SECONDARY,
            "warning": "#FFAA00"
        }
        color = type_colors.get(card_type, COLOR_SECONDARY)
        
        # Header with icon
        header = QHBoxLayout()
        
        icons = {"success": "✅", "error": "❌", "info": "ℹ️", "warning": "⚠️"}
        icon_label = QLabel(icons.get(card_type, "📌"))
        icon_label.setStyleSheet(f"font-size: 16px;")
        header.addWidget(icon_label)
        
        title_label = QLabel(title)
        title_label.setStyleSheet(f"color: {color}; font-weight: bold; font-size: 14px;")
        header.addWidget(title_label)
        header.addStretch()
        
        layout.addLayout(header)
        
        # Details
        if details:
            details_label = QLabel(details)
            details_label.setWordWrap(True)
            details_label.setStyleSheet(f"color: {COLOR_TEXT_DIM}; font-size: 12px;")
            layout.addWidget(details_label)
        
        # Timestamp
        time_label = QLabel(datetime.now().strftime("%H:%M:%S"))
        time_label.setStyleSheet(f"color: {COLOR_TEXT_DIM}; font-size: 10px;")
        time_label.setAlignment(Qt.AlignmentFlag.AlignRight)
        layout.addWidget(time_label)
        
        # Add glow effect
        shadow = QGraphicsDropShadowEffect()
        shadow.setBlurRadius(15)
        shadow.setColor(QColor(color))
        shadow.setOffset(0, 0)
        self.setGraphicsEffect(shadow)


# ============================================================
# MAIN JARVIS WINDOW
# ============================================================

class JarvisWindow(QMainWindow):
    """
    Main JARVIS HUD Window
    
    Features:
    - Frameless and translucent
    - Draggable
    - Arc Reactor center
    - Evidence deck (right)
    - Chat log (bottom)
    """
    
    # Signals for thread-safe updates
    update_status_signal = pyqtSignal(str)
    add_chat_signal = pyqtSignal(str, str)  # role, message
    add_evidence_signal = pyqtSignal(str, str, str)  # title, details, type
    set_reactor_state_signal = pyqtSignal(str)
    update_waveform_signal = pyqtSignal(object, bool)  # audio_data, is_active
    stop_requested = pyqtSignal()  # Interrupt/stop signal
    chat_submitted = pyqtSignal(str)  # Text chat submitted
    
    def __init__(self):
        super().__init__()
        
        self.setWindowTitle("J.A.R.V.I.S.")
        self.setFixedSize(WINDOW_WIDTH, WINDOW_HEIGHT)
        
        # Frameless and translucent
        self.setWindowFlags(
            Qt.WindowType.FramelessWindowHint |
            Qt.WindowType.WindowStaysOnTopHint
        )
        self.setAttribute(Qt.WidgetAttribute.WA_TranslucentBackground)
        
        # For dragging
        self.drag_position = None
        
        # Setup UI
        self._setup_ui()
        self._connect_signals()
        
        # Apply stylesheet
        self.setStyleSheet(STYLESHEET)
        
        # Center on screen
        self._center_on_screen()
    
    def _setup_ui(self):
        """Setup the user interface"""
        # Central widget
        central = QWidget()
        central.setObjectName("centralWidget")
        self.setCentralWidget(central)
        
        main_layout = QVBoxLayout(central)
        main_layout.setContentsMargins(15, 15, 15, 15)
        main_layout.setSpacing(10)
        
        # === TOP BAR ===
        top_bar = QHBoxLayout()
        
        # Title
        title = QLabel("J.A.R.V.I.S.")
        title.setObjectName("titleLabel")
        top_bar.addWidget(title)
        
        top_bar.addStretch()
        
        # Status
        self.status_label = QLabel("READY")
        self.status_label.setObjectName("statusLabel")
        top_bar.addWidget(self.status_label)
        
        # Minimize button
        minimize_btn = QPushButton("−")
        minimize_btn.setFixedSize(30, 30)
        minimize_btn.setToolTip("Minimize (Ctrl+M)")
        minimize_btn.clicked.connect(self.showMinimized)
        top_bar.addWidget(minimize_btn)
        
        # Close button
        close_btn = QPushButton("✕")
        close_btn.setFixedSize(30, 30)
        close_btn.clicked.connect(self.close)
        top_bar.addWidget(close_btn)
        
        main_layout.addLayout(top_bar)
        
        # === MIDDLE SECTION ===
        middle_layout = QHBoxLayout()
        
        # Left panel (stats placeholder)
        left_panel = QFrame()
        left_panel.setObjectName("statusPanel")
        left_panel.setFixedWidth(150)
        left_layout = QVBoxLayout(left_panel)
        
        stats_title = QLabel("📊 Status")
        stats_title.setStyleSheet(f"color: {COLOR_PRIMARY}; font-weight: bold;")
        left_layout.addWidget(stats_title)
        
        self.stats_labels = {}
        for stat in ["API", "Memory", "Voice"]:
            label = QLabel(f"{stat}: —")
            label.setStyleSheet(f"color: {COLOR_TEXT_DIM}; font-size: 11px;")
            self.stats_labels[stat] = label
            left_layout.addWidget(label)
        
        # Process indicator
        self.process_label = QLabel("⏳ Idle")
        self.process_label.setStyleSheet(f"color: {COLOR_SUCCESS}; font-size: 10px; margin-top: 10px;")
        left_layout.addWidget(self.process_label)
        
        # Reminder section
        reminder_title = QLabel("📝 Reminders")
        reminder_title.setStyleSheet(f"color: {COLOR_PRIMARY}; font-weight: bold; margin-top: 15px;")
        left_layout.addWidget(reminder_title)
        
        # Reminder list (scrollable)
        self.reminder_list = QListWidget()
        self.reminder_list.setStyleSheet(f"""
            QListWidget {{
                background: rgba(0, 0, 0, 50);
                border: 1px solid {COLOR_PRIMARY}40;
                border-radius: 5px;
                color: {COLOR_TEXT};
                font-size: 10px;
            }}
            QListWidget::item {{
                padding: 5px;
                border-bottom: 1px solid {COLOR_PRIMARY}20;
            }}
            QListWidget::item:selected {{
                background: {COLOR_PRIMARY}30;
            }}
        """)
        self.reminder_list.setMaximumHeight(150)
        left_layout.addWidget(self.reminder_list)
        
        # Load reminders
        self._load_reminders()
        
        left_layout.addStretch()
        middle_layout.addWidget(left_panel)
        
        # Center (Arc Reactor)
        center_layout = QVBoxLayout()
        center_layout.addStretch()
        
        self.reactor = ArcReactorWidget()
        self.reactor.setFixedSize(150, 150)
        center_layout.addWidget(self.reactor, alignment=Qt.AlignmentFlag.AlignCenter)
        
        # Mode toggle button (Stand-by / PTT)
        self.mode_button = QPushButton("🎧 STAND-BY")
        self.mode_button.setFixedSize(120, 30)
        self.mode_button.setCheckable(True)
        self.mode_button.setStyleSheet(f"""
            QPushButton {{
                background: rgba(0, 255, 255, 20);
                border: 1px solid {COLOR_PRIMARY};
                border-radius: 5px;
                color: {COLOR_PRIMARY};
                font-size: 11px;
            }}
            QPushButton:checked {{
                background: rgba(255, 170, 0, 40);
                border-color: #FFAA00;
                color: #FFAA00;
            }}
        """)
        self.mode_button.toggled.connect(self._on_mode_toggle)
        center_layout.addWidget(self.mode_button, alignment=Qt.AlignmentFlag.AlignCenter)
        
        # Current mode state
        self.voice_mode = "standby"  # "standby" or "ptt"
        
        # Audio Waveform Visualizer
        self.waveform = WaveformWidget(num_bars=25)
        self.waveform.setFixedWidth(200)
        center_layout.addWidget(self.waveform, alignment=Qt.AlignmentFlag.AlignCenter)
        
        # Mic button under reactor
        self.mic_button = QPushButton("🎤")
        self.mic_button.setObjectName("micButton")
        self.mic_button.setFixedSize(60, 60)
        self.mic_button.setCheckable(True)
        center_layout.addWidget(self.mic_button, alignment=Qt.AlignmentFlag.AlignCenter)
        
        # Button row for Stop and shortcuts
        button_row = QHBoxLayout()
        
        # Stop/Interrupt button
        self.stop_button = QPushButton("⏹️ STOP")
        self.stop_button.setFixedSize(80, 30)
        self.stop_button.setStyleSheet(f"""
            QPushButton {{
                background: rgba(255, 51, 51, 30);
                border: 1px solid {COLOR_ERROR};
                border-radius: 5px;
                color: {COLOR_ERROR};
                font-size: 11px;
                font-weight: bold;
            }}
            QPushButton:hover {{
                background: rgba(255, 51, 51, 80);
            }}
            QPushButton:pressed {{
                background: rgba(255, 51, 51, 120);
            }}
        """)
        self.stop_button.setToolTip("Stop speaking (Esc)")
        button_row.addWidget(self.stop_button)
        
        center_layout.addLayout(button_row)
        
        center_layout.addStretch()
        middle_layout.addLayout(center_layout)
        
        # Right panel (Evidence Deck)
        right_panel = QFrame()
        right_panel.setObjectName("statusPanel")
        right_panel.setFixedWidth(300)
        right_layout = QVBoxLayout(right_panel)
        
        evidence_title = QLabel("📋 Evidence Deck")
        evidence_title.setStyleSheet(f"color: {COLOR_PRIMARY}; font-weight: bold;")
        right_layout.addWidget(evidence_title)
        
        # Scroll area for evidence cards
        scroll = QScrollArea()
        scroll.setWidgetResizable(True)
        scroll.setHorizontalScrollBarPolicy(Qt.ScrollBarPolicy.ScrollBarAlwaysOff)
        scroll.setStyleSheet("background: transparent; border: none;")
        
        self.evidence_container = QWidget()
        self.evidence_layout = QVBoxLayout(self.evidence_container)
        self.evidence_layout.setAlignment(Qt.AlignmentFlag.AlignTop)
        self.evidence_layout.setSpacing(8)
        
        scroll.setWidget(self.evidence_container)
        right_layout.addWidget(scroll)
        
        middle_layout.addWidget(right_panel)
        main_layout.addLayout(middle_layout)
        
        # === BOTTOM (Chat Log) ===
        self.chat_log = QTextEdit()
        self.chat_log.setObjectName("chatLog")
        self.chat_log.setReadOnly(True)
        self.chat_log.setMaximumHeight(150)
        self.chat_log.setPlaceholderText("Conversation log will appear here...")
        main_layout.addWidget(self.chat_log)
        
        # === CHAT INPUT ===
        chat_input_layout = QHBoxLayout()
        
        self.chat_input = QLineEdit()
        self.chat_input.setPlaceholderText("Type a message to JARVIS...")
        self.chat_input.setStyleSheet(f"""
            QLineEdit {{
                background: rgba(0, 0, 0, 50);
                border: 1px solid {COLOR_PRIMARY};
                border-radius: 5px;
                color: {COLOR_TEXT};
                padding: 8px;
                font-size: 12px;
            }}
            QLineEdit:focus {{
                border: 1px solid {COLOR_SECONDARY};
                background: rgba(0, 0, 0, 80);
            }}
        """)
        self.chat_input.returnPressed.connect(self._on_chat_submit)
        chat_input_layout.addWidget(self.chat_input)
        
        self.send_button = QPushButton("➤")
        self.send_button.setFixedSize(40, 35)
        self.send_button.setStyleSheet(f"""
            QPushButton {{
                background: {COLOR_PRIMARY}20;
                border: 1px solid {COLOR_PRIMARY};
                border-radius: 5px;
                color: {COLOR_PRIMARY};
                font-size: 14px;
            }}
            QPushButton:hover {{
                background: {COLOR_PRIMARY}40;
            }}
        """)
        self.send_button.clicked.connect(self._on_chat_submit)
        chat_input_layout.addWidget(self.send_button)
        
        self.mute_tts_checkbox = QCheckBox("🔇 Mute TTS")
        self.mute_tts_checkbox.setStyleSheet(f"""
            QCheckBox {{
                color: {COLOR_TEXT_DIM};
                spacing: 5px;
            }}
            QCheckBox::indicator {{
                width: 15px;
                height: 15px;
                background: transparent;
                border: 1px solid {COLOR_PRIMARY};
                border-radius: 3px;
            }}
            QCheckBox::indicator:checked {{
                background: {COLOR_PRIMARY};
            }}
        """)
        self.mute_tts_checkbox.setToolTip("Don't speak response for text messages")
        chat_input_layout.addWidget(self.mute_tts_checkbox)
        
        main_layout.addLayout(chat_input_layout)
    
    def _connect_signals(self):
        """Connect signals for thread-safe updates"""
        self.update_status_signal.connect(self._update_status)
        self.add_chat_signal.connect(self._add_chat)
        self.add_evidence_signal.connect(self._add_evidence)
        self.set_reactor_state_signal.connect(self._set_reactor_state)
        self.update_waveform_signal.connect(self._update_waveform)
    
    def _center_on_screen(self):
        """Center window on screen"""
        screen = QApplication.primaryScreen().geometry()
        x = (screen.width() - self.width()) // 2
        y = (screen.height() - self.height()) // 2
        self.move(x, y)
    
    # === Public methods (thread-safe) ===
    
    def update_status(self, status: str):
        """Update status label (thread-safe)"""
        self.update_status_signal.emit(status)
    
    def add_chat(self, role: str, message: str):
        """Add message to chat log (thread-safe)"""
        self.add_chat_signal.emit(role, message)
    
    def add_evidence(self, title: str, details: str, card_type: str = "info"):
        """Add evidence card (thread-safe)"""
        self.add_evidence_signal.emit(title, details, card_type)
    
    def set_reactor_state(self, state: str):
        """Set reactor state (thread-safe)"""
        self.set_reactor_state_signal.emit(state)
    
    def update_waveform(self, audio_data, is_active: bool = False):
        """Update waveform visualizer (thread-safe)"""
        self.update_waveform_signal.emit(audio_data, is_active)
    
    def force_focus(self):
        """Force window to front and focus"""
        self.show()
        self.raise_()
        self.activateWindow()
        self.setWindowState(
            self.windowState() & ~Qt.WindowState.WindowMinimized | Qt.WindowState.WindowActive
        )
    
    # === Internal slot methods ===
    
    def _update_status(self, status: str):
        """Internal: Update status label"""
        self.status_label.setText(status.upper())
        
        # Color based on status
        if "error" in status.lower():
            color = COLOR_ERROR
        elif "ready" in status.lower():
            color = COLOR_SUCCESS
        elif "listening" in status.lower():
            color = COLOR_PRIMARY
        else:
            color = COLOR_SECONDARY
        
        self.status_label.setStyleSheet(f"color: {color}; font-size: 14px;")
    
    def _add_chat(self, role: str, message: str):
        """Internal: Add message to chat log"""
        timestamp = datetime.now().strftime("%H:%M")
        
        if role.lower() == "user":
            formatted = f'<span style="color: {COLOR_PRIMARY}">[{timestamp}] You:</span> {message}'
        else:
            formatted = f'<span style="color: {COLOR_SECONDARY}">[{timestamp}] JARVIS:</span> {message}'
        
        self.chat_log.append(formatted)
        
        # Auto-scroll to bottom
        scrollbar = self.chat_log.verticalScrollBar()
        scrollbar.setValue(scrollbar.maximum())
    
    def _add_evidence(self, title: str, details: str, card_type: str):
        """Internal: Add evidence card"""
        card = EvidenceCard(title, details, card_type)
        self.evidence_layout.insertWidget(0, card)  # Add at top
        
        # Limit cards to 30 (increased from 10)
        while self.evidence_layout.count() > 30:
            item = self.evidence_layout.takeAt(self.evidence_layout.count() - 1)
            if item.widget():
                item.widget().deleteLater()
    
    def _set_reactor_state(self, state: str):
        """Internal: Set reactor state"""
        self.reactor.set_state(state)
    
    def _update_waveform(self, audio_data, is_active: bool):
        """Internal: Update waveform visualizer"""
        self.waveform.set_active(is_active)
        if audio_data is not None:
            self.waveform.update_levels(audio_data)
        else:
            self.waveform.set_random_animation(is_active)
    
    def _load_reminders(self):
        """Load reminders into the reminder list widget"""
        try:
            from reminder_engine import get_reminder_manager
            manager = get_reminder_manager()
            reminders = manager.get_all_active()
            
            self.reminder_list.clear()
            
            if not reminders:
                self.reminder_list.addItem("No reminders")
            else:
                for r in sorted(reminders, key=lambda x: x.due_datetime)[:10]:
                    time_str = r.due_datetime.strftime("%d/%m %H:%M")
                    item_text = f"📌 {time_str}\n   {r.message[:30]}"
                    self.reminder_list.addItem(item_text)
        except Exception as e:
            self.reminder_list.addItem(f"Error: {e}")
    
    def update_process(self, process: str):
        """Update process status indicator"""
        process_icons = {
            "idle": ("⏳ Idle", COLOR_TEXT_DIM),
            "listening": ("🎤 Listening...", COLOR_SUCCESS),
            "transcribing": ("📝 Transcribing...", COLOR_PRIMARY),
            "thinking": ("🧠 Thinking...", COLOR_SECONDARY),
            "speaking": ("🔊 Speaking...", COLOR_SUCCESS),
            "executing": ("⚡ Executing...", COLOR_PRIMARY),
        }
        
        text, color = process_icons.get(process.lower(), ("⏳ " + process, COLOR_TEXT_DIM))
        self.process_label.setText(text)
        self.process_label.setStyleSheet(f"color: {color}; font-size: 10px; margin-top: 10px;")
    
    def refresh_reminders(self):
        """Public method to refresh reminder list"""
        self._load_reminders()
    
    def _on_mode_toggle(self, checked: bool):
        """Handle mode toggle button"""
        if checked:
            self.voice_mode = "ptt"
            self.mode_button.setText("🎙️ PUSH-TO-TALK")
            self.mic_button.setToolTip("Hold to talk")
        else:
            self.voice_mode = "standby"
            self.mode_button.setText("🎧 STAND-BY")
            self.mic_button.setToolTip("Toggle listening")
    
    def get_voice_mode(self) -> str:
        """Get current voice mode: 'standby' or 'ptt'"""
        return self.voice_mode
    
    def _on_chat_submit(self):
        """Handle chat input submission"""
        text = self.chat_input.text().strip()
        if text:
            self.add_chat("user", text)
            self.chat_submitted.emit(text)
            self.chat_input.clear()
    
    def is_tts_muted(self) -> bool:
        """Check if TTS is muted for chat responses"""
        return self.mute_tts_checkbox.isChecked()
    
    def update_stats(self, stats: dict):
        """Update stats display"""
        for key, value in stats.items():
            if key in self.stats_labels:
                self.stats_labels[key].setText(f"{key}: {value}")
    
    # === Window dragging ===
    
    def mousePressEvent(self, event: QMouseEvent):
        """Handle mouse press for dragging"""
        if event.button() == Qt.MouseButton.LeftButton:
            self.drag_position = event.globalPosition().toPoint() - self.frameGeometry().topLeft()
            event.accept()
    
    def mouseMoveEvent(self, event: QMouseEvent):
        """Handle mouse move for dragging"""
        if event.buttons() == Qt.MouseButton.LeftButton and self.drag_position:
            self.move(event.globalPosition().toPoint() - self.drag_position)
            event.accept()
    
    def mouseReleaseEvent(self, event: QMouseEvent):
        """Handle mouse release"""
        self.drag_position = None
    
    def keyPressEvent(self, event):
        """Handle keyboard shortcuts"""
        from PyQt6.QtCore import Qt
        
        key = event.key()
        modifiers = event.modifiers()
        
        # Escape = Stop speaking
        if key == Qt.Key.Key_Escape:
            self.stop_requested.emit()
            event.accept()
        
        # Ctrl+M = Minimize
        elif key == Qt.Key.Key_M and modifiers == Qt.KeyboardModifier.ControlModifier:
            self.showMinimized()
            event.accept()
        
        # Space = Toggle mic (for PTT)
        elif key == Qt.Key.Key_Space:
            if not event.isAutoRepeat():  # Ignore held key repeats
                self.mic_button.click()
            event.accept()
        
        else:
            super().keyPressEvent(event)


# ============================================================
# Test function
# ============================================================

def test_gui():
    """Test GUI standalone"""
    app = QApplication(sys.argv)
    
    window = JarvisWindow()
    window.show()
    
    # Add some test data
    window.add_chat("user", "Jarvis, cari file skripsi")
    window.add_chat("jarvis", "Baik boss, sedang mencari file...")
    
    window.add_evidence("File Ditemukan", "skripsi_bab1.docx", "success")
    window.add_evidence("API Status", "16 keys available", "info")
    window.add_evidence("Error Example", "Connection timeout", "error")
    
    window.update_stats({"API": "OK", "Memory": "5 items", "Voice": "Ready"})
    
    # Simulate states
    def cycle_states():
        states = ["idle", "listening", "processing", "error"]
        idx = 0
        def next_state():
            nonlocal idx
            window.set_reactor_state(states[idx % len(states)])
            window.update_status(states[idx % len(states)])
            idx += 1
        
        timer = QTimer()
        timer.timeout.connect(next_state)
        timer.start(2000)
        return timer
    
    # Keep timer reference
    timer = cycle_states()
    
    sys.exit(app.exec())


if __name__ == "__main__":
    test_gui()
