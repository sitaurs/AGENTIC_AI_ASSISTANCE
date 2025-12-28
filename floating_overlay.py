# ============================================================
# JARVIS OS - Floating Overlay System
# Compact HUD Popups for PTT Mode
# ============================================================

"""
Features:
- Floating spectrum popup (top-right corner)
- Organic blob animation responding to audio
- Bounce in/out animations
- Mini status popup for thinking/executing
- Subtitle display when JARVIS speaks

Based on the reference images:
- Circular organic blob that pulses with audio
- Neon cyan/purple gradient glow
- Dark transparent background
"""

import sys
import math
import random
from typing import Optional, List
from datetime import datetime

from PyQt6.QtWidgets import (
    QWidget, QVBoxLayout, QHBoxLayout, QLabel, 
    QGraphicsDropShadowEffect, QApplication, QLineEdit
)
from PyQt6.QtCore import (
    Qt, QTimer, QPropertyAnimation, QEasingCurve,
    pyqtSignal, QPoint, QRectF, QPointF, QSize
)
from PyQt6.QtGui import (
    QFont, QColor, QPainter, QPen, QBrush,
    QRadialGradient, QLinearGradient, QPainterPath,
    QCursor
)
import numpy as np
import warnings
import os

# Suppress Windows-specific UpdateLayeredWindowIndirect warnings
# This occurs on multi-monitor setups with different DPI scaling
os.environ.setdefault('QT_LOGGING_RULES', '*.warning=false;qt.qpa.window.warning=false')

from config import (
    COLOR_PRIMARY, COLOR_SECONDARY, COLOR_TEXT,
    FONT_FAMILY
)


# ============================================================
# HELPER FUNCTIONS
# ============================================================

def get_active_screen_geometry():
    """
    Get the geometry of the screen where the cursor is located.
    This properly handles multi-monitor setups.
    
    Returns:
        QRect: Available geometry of the active screen
    """
    cursor_pos = QCursor.pos()
    
    # Find which screen the cursor is on
    for screen in QApplication.screens():
        if screen.geometry().contains(cursor_pos):
            return screen.availableGeometry()
    
    # Fallback to primary screen
    return get_active_screen_geometry()


# ============================================================
# ORGANIC SPECTRUM WIDGET
# ============================================================

class OrganicSpectrumWidget(QWidget):
    """
    Premium Organic Blob Spectrum Visualizer
    
    Creates a beautiful glowing sphere/blob like reference images:
    - Multi-layer glow effects
    - Smooth organic morphing
    - Audio-reactive with natural movement
    - Particle-like dotted outer ring
    """
    
    def __init__(self, size: int = 150, parent=None):
        super().__init__(parent)
        
        self.blob_size = size
        self.setFixedSize(size + 80, size + 80)  # Extra padding for outer glow
        
        # Audio reactive properties
        self.audio_intensity = 0.0  # Overall volume 0-1
        self.target_intensity = 0.0
        self.freq_bands = [0.0] * 8  # 8 frequency bands
        self.target_freq_bands = [0.0] * 8
        
        # Blob shape control - points around circumference
        self.num_points = 128  # More points = smoother blob
        self.base_radius = size // 2 - 15
        
        # Perlin-like noise for organic movement
        self.phase_offsets = [random.uniform(0, 2*math.pi) for _ in range(self.num_points)]
        self.phase_speeds = [random.uniform(0.5, 1.5) for _ in range(self.num_points)]
        self.amplitude_offsets = [random.uniform(0, 2*math.pi) for _ in range(8)]
        
        # Animation state
        self.time = 0.0
        self.is_active = False
        self.breath_phase = 0.0  # Slow breathing when idle
        
        # Color scheme - cyan/teal with purple hints
        self.color_core = QColor(180, 255, 255)  # Bright core
        self.color_mid = QColor(0, 220, 255)     # Cyan
        self.color_outer = QColor(100, 180, 255)  # Light blue
        self.color_glow = QColor(0, 200, 255)    # Glow
        self.color_accent = QColor(150, 100, 255)  # Purple accent
        
        # Outer ring particles
        self.num_particles = 72
        self.particle_phases = [random.uniform(0, 2*math.pi) for _ in range(self.num_particles)]
        
        # Animation timer - 60 FPS for smooth animation
        self.timer = QTimer(self)
        self.timer.timeout.connect(self._animate)
        self.timer.start(16)  # ~60 FPS
    
    def set_active(self, active: bool):
        """Set whether actively receiving audio"""
        self.is_active = active
        if not active:
            self.target_intensity = 0.0
            self.target_freq_bands = [0.0] * 8
    
    def update_audio(self, audio_data):
        """
        Update visualization from audio data
        
        Args:
            audio_data: numpy array of audio samples
        """
        if audio_data is None or len(audio_data) == 0:
            return
        
        # Convert to numpy
        if not isinstance(audio_data, np.ndarray):
            audio_data = np.array(audio_data)
        
        audio_data = np.abs(audio_data).astype(float)
        
        # Calculate overall intensity (RMS)
        rms = np.sqrt(np.mean(audio_data ** 2))
        self.target_intensity = min(1.0, rms * 12)
        
        # Split into frequency bands (simplified FFT-like)
        chunk_size = max(1, len(audio_data) // 8)
        for i in range(8):
            start = i * chunk_size
            end = min(start + chunk_size, len(audio_data))
            if start < len(audio_data):
                segment = audio_data[start:end]
                band_level = np.sqrt(np.mean(segment ** 2))
                # Apply frequency weighting (bass heavier)
                weight = 1.0 + (7 - i) * 0.15
                self.target_freq_bands[i] = min(1.0, band_level * 10 * weight)
    
    def set_random_pulse(self, active: bool):
        """Generate random pulsing for demo/speaking mode"""
        if active:
            self.target_intensity = random.uniform(0.3, 0.7)
            for i in range(8):
                self.target_freq_bands[i] = random.uniform(0.2, 0.6)
        else:
            self.target_intensity = 0.0
            self.target_freq_bands = [0.0] * 8
    
    def _animate(self):
        """Animation tick - smooth transitions"""
        self.time += 0.016  # ~60fps delta
        self.breath_phase += 0.02
        
        # Smooth audio intensity
        lerp_speed = 0.15 if self.is_active else 0.08
        self.audio_intensity += (self.target_intensity - self.audio_intensity) * lerp_speed
        
        # Smooth frequency bands
        for i in range(8):
            self.freq_bands[i] += (self.target_freq_bands[i] - self.freq_bands[i]) * lerp_speed
        
        self.update()
    
    def _get_blob_radius(self, angle: float, index: int) -> float:
        """Calculate blob radius at given angle with organic deformation"""
        # Base breathing
        breath = math.sin(self.breath_phase) * 3
        
        # Multiple noise layers for organic look
        noise1 = math.sin(angle * 3 + self.time * 2 + self.phase_offsets[index % len(self.phase_offsets)]) * 4
        noise2 = math.sin(angle * 5 + self.time * 1.5 + self.phase_offsets[(index * 2) % len(self.phase_offsets)]) * 2
        noise3 = math.sin(angle * 7 + self.time * 3) * 1.5
        
        # Audio reactive deformation
        freq_index = int((angle / (2 * math.pi)) * 8) % 8
        audio_push = self.freq_bands[freq_index] * 20 * self.audio_intensity
        
        # Overall intensity pulse
        intensity_pulse = self.audio_intensity * 8
        
        base = self.base_radius + breath + noise1 + noise2 + noise3
        
        if self.is_active:
            base += audio_push + intensity_pulse
        
        return base
    
    def paintEvent(self, event):
        """Draw the premium organic blob spectrum"""
        painter = QPainter(self)
        painter.setRenderHint(QPainter.RenderHint.Antialiasing)
        painter.setRenderHint(QPainter.RenderHint.SmoothPixmapTransform)
        
        center = QPointF(self.width() / 2, self.height() / 2)
        
        # ========== LAYER 1: Outer glow (large, soft) ==========
        outer_glow_radius = self.base_radius + 35 + self.audio_intensity * 10
        outer_gradient = QRadialGradient(center.x(), center.y(), outer_glow_radius)
        glow_alpha = int(30 + self.audio_intensity * 50)
        outer_gradient.setColorAt(0, QColor(0, 200, 255, glow_alpha))
        outer_gradient.setColorAt(0.4, QColor(80, 150, 255, glow_alpha // 2))
        outer_gradient.setColorAt(0.7, QColor(120, 80, 255, glow_alpha // 4))
        outer_gradient.setColorAt(1, QColor(0, 0, 0, 0))
        
        painter.setBrush(outer_gradient)
        painter.setPen(Qt.PenStyle.NoPen)
        painter.drawEllipse(center, outer_glow_radius, outer_glow_radius)
        
        # ========== LAYER 2: Particle ring ==========
        particle_radius = self.base_radius + 18 + self.audio_intensity * 5
        for i in range(self.num_particles):
            angle = (i / self.num_particles) * 2 * math.pi
            # Wobble each particle
            wobble = math.sin(self.time * 3 + self.particle_phases[i]) * 3
            r = particle_radius + wobble
            
            px = center.x() + r * math.cos(angle)
            py = center.y() + r * math.sin(angle)
            
            # Particle alpha based on audio
            freq_idx = i % 8
            alpha = int(60 + self.freq_bands[freq_idx] * 150)
            size = 1.5 + self.freq_bands[freq_idx] * 2
            
            particle_color = QColor(0, 230, 255, alpha)
            painter.setBrush(particle_color)
            painter.drawEllipse(QPointF(px, py), size, size)
        
        # ========== LAYER 3: Main blob shape ==========
        blob_path = QPainterPath()
        points = []
        
        for i in range(self.num_points):
            angle = (i / self.num_points) * 2 * math.pi
            radius = self._get_blob_radius(angle, i)
            
            x = center.x() + radius * math.cos(angle)
            y = center.y() + radius * math.sin(angle)
            points.append(QPointF(x, y))
        
        # Smooth curve through points
        if points:
            blob_path.moveTo(points[0])
            
            for i in range(len(points)):
                curr = points[i]
                next_pt = points[(i + 1) % len(points)]
                
                # Catmull-Rom to Bezier conversion for smoothness
                mid = QPointF((curr.x() + next_pt.x()) / 2, (curr.y() + next_pt.y()) / 2)
                blob_path.quadTo(curr, mid)
            
            blob_path.closeSubpath()
        
        # Blob gradient fill
        blob_gradient = QRadialGradient(center.x(), center.y() - 10, self.base_radius + 10)
        core_alpha = int(180 + self.audio_intensity * 50)
        blob_gradient.setColorAt(0, QColor(200, 255, 255, core_alpha))
        blob_gradient.setColorAt(0.3, QColor(0, 220, 255, int(core_alpha * 0.7)))
        blob_gradient.setColorAt(0.6, QColor(50, 180, 255, int(core_alpha * 0.5)))
        blob_gradient.setColorAt(1, QColor(100, 120, 255, int(core_alpha * 0.3)))
        
        painter.setBrush(blob_gradient)
        painter.setPen(Qt.PenStyle.NoPen)
        painter.drawPath(blob_path)
        
        # ========== LAYER 4: Blob edge glow ==========
        edge_alpha = int(150 + self.audio_intensity * 100)
        edge_pen = QPen(QColor(0, 255, 255, edge_alpha), 2.5)
        painter.setPen(edge_pen)
        painter.setBrush(Qt.BrushStyle.NoBrush)
        painter.drawPath(blob_path)
        
        # Softer outer edge
        soft_edge = QPen(QColor(100, 200, 255, edge_alpha // 2), 5)
        painter.setPen(soft_edge)
        painter.drawPath(blob_path)
        
        # ========== LAYER 5: Inner core glow ==========
        core_radius = self.base_radius * 0.35 + self.audio_intensity * 5
        core_gradient = QRadialGradient(center.x(), center.y() - 5, core_radius)
        core_gradient.setColorAt(0, QColor(255, 255, 255, 200))
        core_gradient.setColorAt(0.5, QColor(200, 255, 255, 120))
        core_gradient.setColorAt(1, QColor(0, 220, 255, 0))
        
        painter.setBrush(core_gradient)
        painter.setPen(Qt.PenStyle.NoPen)
        painter.drawEllipse(center, core_radius, core_radius)
        
        # ========== LAYER 6: Highlight specks ==========
        if self.is_active and self.audio_intensity > 0.2:
            num_specks = int(5 + self.audio_intensity * 10)
            for i in range(num_specks):
                speck_angle = (i / num_specks) * 2 * math.pi + self.time * 2
                speck_r = self.base_radius * 0.6 + math.sin(self.time * 4 + i) * 10
                
                sx = center.x() + speck_r * math.cos(speck_angle)
                sy = center.y() + speck_r * math.sin(speck_angle)
                
                speck_alpha = int(100 + self.audio_intensity * 100)
                speck_size = 1 + self.audio_intensity * 2
                
                painter.setBrush(QColor(255, 255, 255, speck_alpha))
                painter.drawEllipse(QPointF(sx, sy), speck_size, speck_size)


# ============================================================
# FLOATING SPECTRUM OVERLAY
# ============================================================

class FloatingSpectrumOverlay(QWidget):
    """
    Floating popup with spectrum visualization
    
    Features:
    - Appears at top-right corner
    - Bounce in animation (from top)
    - Bounce out animation (to right)
    - Shows subtitle when JARVIS speaks
    """
    
    # Signals
    closed = pyqtSignal()
    
    def __init__(self, parent=None):
        super().__init__(parent)
        
        # Window setup - frameless, always on top, transparent
        self.setWindowFlags(
            Qt.WindowType.FramelessWindowHint |
            Qt.WindowType.WindowStaysOnTopHint |
            Qt.WindowType.Tool  # Don't show in taskbar
        )
        self.setAttribute(Qt.WidgetAttribute.WA_TranslucentBackground)
        self.setAttribute(Qt.WidgetAttribute.WA_ShowWithoutActivating)  # Don't steal focus
        
        # Size - larger to accommodate premium spectrum
        self.popup_width = 320
        self.popup_height = 280
        self.setFixedSize(self.popup_width, self.popup_height)
        
        # Mode: "listening" or "speaking"
        self.mode = "listening"
        
        # Setup UI
        self._setup_ui()
        
        # Animation
        self._x_offset = 0
        self._y_offset = -self.popup_height  # Start above screen
        self.animation = None
        
        # Position at top-right
        self._position_at_top_right()
    
    def _setup_ui(self):
        """Setup the overlay UI"""
        layout = QVBoxLayout(self)
        layout.setContentsMargins(10, 10, 10, 10)
        layout.setSpacing(5)
        
        # Background frame
        self.frame = QWidget()
        self.frame.setStyleSheet(f"""
            QWidget {{
                background-color: rgba(15, 15, 25, 230);
                border: 2px solid {COLOR_PRIMARY};
                border-radius: 15px;
            }}
        """)
        frame_layout = QVBoxLayout(self.frame)
        frame_layout.setContentsMargins(10, 10, 10, 10)
        
        # Mode indicator label
        self.mode_label = QLabel("🎤 LISTENING...")
        self.mode_label.setAlignment(Qt.AlignmentFlag.AlignCenter)
        self.mode_label.setStyleSheet(f"""
            color: {COLOR_PRIMARY};
            font-family: {FONT_FAMILY};
            font-size: 11px;
            font-weight: bold;
            padding: 3px;
        """)
        frame_layout.addWidget(self.mode_label)
        
        # Spectrum widget
        self.spectrum = OrganicSpectrumWidget(size=160)
        frame_layout.addWidget(self.spectrum, alignment=Qt.AlignmentFlag.AlignCenter)
        
        # Subtitle label (for JARVIS speech)
        self.subtitle_label = QLabel("")
        self.subtitle_label.setAlignment(Qt.AlignmentFlag.AlignCenter)
        self.subtitle_label.setWordWrap(True)
        self.subtitle_label.setMaximumHeight(40)
        self.subtitle_label.setStyleSheet(f"""
            color: {COLOR_TEXT};
            font-family: {FONT_FAMILY};
            font-size: 11px;
            padding: 5px;
            background: rgba(0, 0, 0, 50);
            border-radius: 5px;
        """)
        self.subtitle_label.hide()  # Hidden by default
        frame_layout.addWidget(self.subtitle_label)
        
        layout.addWidget(self.frame)
        
        # Add glow effect
        shadow = QGraphicsDropShadowEffect()
        shadow.setBlurRadius(25)
        shadow.setColor(QColor(COLOR_PRIMARY))
        shadow.setOffset(0, 0)
        self.frame.setGraphicsEffect(shadow)
    
    def _position_at_top_right(self):
        """Position popup at top-right of screen"""
        screen = get_active_screen_geometry()
        # Use screen offset for multi-monitor support
        x = screen.x() + screen.width() - self.popup_width - 30
        y = screen.y() + 30
        self.target_pos = QPoint(x, y)
        # Start position above visible area but not too far
        self.move(x, screen.y() - self.popup_height)
    
    def set_mode(self, mode: str):
        """Set mode: 'listening' or 'speaking'"""
        self.mode = mode
        if mode == "listening":
            self.mode_label.setText("🎤 LISTENING...")
            self.mode_label.setStyleSheet(f"""
                color: {COLOR_PRIMARY};
                font-family: {FONT_FAMILY};
                font-size: 11px;
                font-weight: bold;
            """)
            self.subtitle_label.hide()
        else:
            self.mode_label.setText("🔊 JARVIS")
            self.mode_label.setStyleSheet(f"""
                color: {COLOR_SECONDARY};
                font-family: {FONT_FAMILY};
                font-size: 11px;
                font-weight: bold;
            """)
    
    def set_subtitle(self, text: str):
        """Set subtitle text (for JARVIS speech)"""
        if text:
            # Truncate if too long
            if len(text) > 80:
                text = text[:77] + "..."
            self.subtitle_label.setText(text)
            self.subtitle_label.show()
        else:
            self.subtitle_label.hide()
    
    def update_audio(self, audio_data):
        """Update spectrum from audio data"""
        self.spectrum.update_audio(audio_data)
    
    def set_active(self, active: bool):
        """Set spectrum active state"""
        self.spectrum.set_active(active)
        if active:
            self.spectrum.set_random_pulse(True)
    
    def show_with_animation(self):
        """Show with slide-in animation from right"""
        self._position_at_top_right()
        screen = get_active_screen_geometry()
        
        # Start position: slightly to the right (within screen bounds)
        start_pos = QPoint(screen.x() + screen.width() + 10, self.target_pos.y())
        # Clamp to ensure it's valid
        start_pos = QPoint(min(start_pos.x(), screen.x() + screen.width()), self.target_pos.y())
        
        self.move(self.target_pos)  # Start at target, animate opacity instead
        self.show()
        
        # Slide in from right
        self.animation = QPropertyAnimation(self, b"pos")
        self.animation.setDuration(350)
        self.animation.setStartValue(QPoint(self.target_pos.x() + 100, self.target_pos.y()))
        self.animation.setEndValue(self.target_pos)
        self.animation.setEasingCurve(QEasingCurve.Type.OutBack)
        self.animation.start()
    
    def hide_with_animation(self, direction: str = "right"):
        """Hide with slide-out animation"""
        screen = get_active_screen_geometry()
        
        # Slide out to right (stay within reasonable bounds)
        end_pos = QPoint(self.target_pos.x() + 150, self.target_pos.y())
        
        self.animation = QPropertyAnimation(self, b"pos")
        self.animation.setDuration(250)
        self.animation.setStartValue(self.pos())
        self.animation.setEndValue(end_pos)
        self.animation.setEasingCurve(QEasingCurve.Type.InBack)
        self.animation.finished.connect(self._on_hide_done)
        self.animation.start()
    
    def _on_hide_done(self):
        """Called when hide animation completes"""
        self.hide()
        self.closed.emit()


# ============================================================
# MINI STATUS POPUP
# ============================================================

class MiniStatusPopup(QWidget):
    """
    Small popup showing processing status
    
    Shows between recording end and JARVIS response:
    - "Thinking..."
    - "Executing action..."
    - etc.
    """
    
    def __init__(self, parent=None):
        super().__init__(parent)
        
        # Window setup
        self.setWindowFlags(
            Qt.WindowType.FramelessWindowHint |
            Qt.WindowType.WindowStaysOnTopHint |
            Qt.WindowType.Tool
        )
        self.setAttribute(Qt.WidgetAttribute.WA_TranslucentBackground)
        self.setAttribute(Qt.WidgetAttribute.WA_ShowWithoutActivating)
        self.setAttribute(Qt.WidgetAttribute.WA_NoSystemBackground, True)
        
        # Size - ensure it's reasonable
        self.popup_width = 200
        self.popup_height = 55
        self.setFixedSize(self.popup_width, self.popup_height)
        self.setMinimumSize(self.popup_width, self.popup_height)
        self.setMaximumSize(self.popup_width, self.popup_height)
        
        # Setup UI
        self._setup_ui()
        
        # Animation
        self.animation = None
        self.dot_timer = QTimer(self)
        self.dot_timer.timeout.connect(self._animate_dots)
        self.dot_count = 0
    
    def _setup_ui(self):
        """Setup the mini popup UI"""
        layout = QVBoxLayout(self)
        layout.setContentsMargins(5, 5, 5, 5)
        
        # Frame
        self.frame = QWidget()
        self.frame.setStyleSheet(f"""
            QWidget {{
                background-color: rgba(20, 20, 30, 220);
                border: 1px solid {COLOR_SECONDARY};
                border-radius: 10px;
            }}
        """)
        frame_layout = QHBoxLayout(self.frame)
        frame_layout.setContentsMargins(10, 5, 10, 5)
        
        # Icon
        self.icon_label = QLabel("🧠")
        self.icon_label.setStyleSheet("font-size: 18px;")
        frame_layout.addWidget(self.icon_label)
        
        # Status text
        self.status_label = QLabel("Thinking...")
        self.status_label.setStyleSheet(f"""
            color: {COLOR_SECONDARY};
            font-family: {FONT_FAMILY};
            font-size: 12px;
            font-weight: bold;
        """)
        frame_layout.addWidget(self.status_label)
        frame_layout.addStretch()
        
        layout.addWidget(self.frame)
        
        # Glow
        shadow = QGraphicsDropShadowEffect()
        shadow.setBlurRadius(15)
        shadow.setColor(QColor(COLOR_SECONDARY))
        shadow.setOffset(0, 0)
        self.frame.setGraphicsEffect(shadow)
    
    def _position_at_top_right(self):
        """Position at top-right (below spectrum position)"""
        screen = get_active_screen_geometry()
        # Ensure x is within screen bounds
        x = max(0, min(screen.x() + screen.width() - self.popup_width - 30, screen.x() + screen.width() - 50))
        y = screen.y() + 50  # A bit lower than spectrum, account for screen offset
        self.target_pos = QPoint(x, y)
    
    def set_status(self, icon: str, text: str):
        """Set status icon and text"""
        self.icon_label.setText(icon)
        self.base_text = text
        self.status_label.setText(text)
        self.dot_count = 0
    
    def _animate_dots(self):
        """Animate the loading dots"""
        self.dot_count = (self.dot_count + 1) % 4
        dots = "." * self.dot_count
        self.status_label.setText(f"{self.base_text}{dots}")
    
    def show_with_animation(self):
        """Show with fade-in and position"""
        self._position_at_top_right()
        
        # Ensure start position is within screen bounds (slide down from top)
        screen = get_active_screen_geometry()
        start_x = self.target_pos.x()
        start_y = max(screen.y(), self.target_pos.y() - 30)  # Start slightly above, but within screen
        
        self.move(QPoint(start_x, start_y))
        self.show()
        
        # Start dot animation
        self.dot_timer.start(400)
        
        # Slide down animation
        self.animation = QPropertyAnimation(self, b"pos")
        self.animation.setDuration(200)
        self.animation.setStartValue(QPoint(start_x, start_y))
        self.animation.setEndValue(self.target_pos)
        self.animation.setEasingCurve(QEasingCurve.Type.OutCubic)
        self.animation.start()
    
    def hide_with_animation(self):
        """Hide with animation"""
        self.dot_timer.stop()
        
        # Stay in place and just fade/hide - avoid moving out of screen
        screen = get_active_screen_geometry()
        # Slide up instead of right to stay within bounds
        end_x = self.target_pos.x()
        end_y = max(screen.y(), self.target_pos.y() - 30)
        end_pos = QPoint(end_x, end_y)
        
        self.animation = QPropertyAnimation(self, b"pos")
        self.animation.setDuration(150)
        self.animation.setStartValue(self.pos())
        self.animation.setEndValue(end_pos)
        self.animation.setEasingCurve(QEasingCurve.Type.InCubic)
        self.animation.finished.connect(self.hide)
        self.animation.start()


# ============================================================
# FLOATING TEXT INPUT (Win+Y)
# ============================================================

class FloatingTextInput(QWidget):
    """
    Floating text input popup - appears at top center
    
    - Win+Y to show/hide
    - Auto-focus for immediate typing
    - Enter to submit
    - Escape to cancel
    """
    
    text_submitted = pyqtSignal(str)
    cancelled = pyqtSignal()
    
    def __init__(self, parent=None):
        super().__init__(parent)
        
        # Window setup
        self.setWindowFlags(
            Qt.WindowType.FramelessWindowHint | 
            Qt.WindowType.WindowStaysOnTopHint |
            Qt.WindowType.Tool
        )
        self.setAttribute(Qt.WidgetAttribute.WA_TranslucentBackground)
        
        # Size
        self.popup_width = 500
        self.popup_height = 60
        self.setFixedSize(self.popup_width, self.popup_height)
        
        # Target position (will be calculated)
        self.target_pos = QPoint(0, 0)
        
        # Animation
        self.animation = None
        
        self._setup_ui()
    
    def _setup_ui(self):
        """Setup the text input UI"""
        layout = QVBoxLayout(self)
        layout.setContentsMargins(0, 0, 0, 0)
        
        # Main frame
        self.frame = QWidget()
        self.frame.setStyleSheet(f"""
            QWidget {{
                background-color: rgba(15, 15, 25, 0.95);
                border: 2px solid {COLOR_PRIMARY};
                border-radius: 30px;
            }}
        """)
        
        frame_layout = QHBoxLayout(self.frame)
        frame_layout.setContentsMargins(20, 10, 20, 10)
        frame_layout.setSpacing(15)
        
        # Icon/indicator
        self.icon_label = QLabel("✏️")
        self.icon_label.setStyleSheet(f"""
            color: {COLOR_PRIMARY};
            font-size: 20px;
            background: transparent;
            border: none;
        """)
        self.icon_label.setFixedWidth(30)
        
        # Text input
        self.text_input = QLineEdit()
        self.text_input.setPlaceholderText("Type your message to JARVIS...")
        self.text_input.setStyleSheet(f"""
            QLineEdit {{
                background-color: transparent;
                border: none;
                color: white;
                font-family: 'Segoe UI', sans-serif;
                font-size: 16px;
                padding: 5px;
            }}
            QLineEdit::placeholder {{
                color: rgba(255, 255, 255, 0.4);
            }}
        """)
        self.text_input.returnPressed.connect(self._on_submit)
        
        # Send button indicator
        self.send_hint = QLabel("↵")
        self.send_hint.setStyleSheet(f"""
            color: rgba(255, 255, 255, 0.3);
            font-size: 18px;
            background: transparent;
            border: none;
        """)
        self.send_hint.setFixedWidth(25)
        
        frame_layout.addWidget(self.icon_label)
        frame_layout.addWidget(self.text_input, 1)
        frame_layout.addWidget(self.send_hint)
        
        layout.addWidget(self.frame)
        
        # Glow effect
        shadow = QGraphicsDropShadowEffect()
        shadow.setBlurRadius(25)
        shadow.setColor(QColor(COLOR_PRIMARY))
        shadow.setOffset(0, 0)
        self.frame.setGraphicsEffect(shadow)
    
    def _position_at_top_center(self):
        """Position at top center of screen"""
        screen = get_active_screen_geometry()
        x = screen.x() + (screen.width() - self.popup_width) // 2
        y = screen.y() + 30
        self.target_pos = QPoint(x, y)
        
        # Start position (above screen)
        self.start_pos = QPoint(x, screen.y() - self.popup_height - 20)
    
    def keyPressEvent(self, event):
        """Handle key press events"""
        if event.key() == Qt.Key.Key_Escape:
            self.hide_with_animation()
            self.cancelled.emit()
        else:
            super().keyPressEvent(event)
    
    def _on_submit(self):
        """Handle text submission"""
        text = self.text_input.text().strip()
        if text:
            self.text_input.clear()
            self.hide_with_animation()
            self.text_submitted.emit(text)
    
    def show_with_animation(self):
        """Show with slide-in animation from top"""
        self._position_at_top_center()
        
        # Start at target position (no off-screen animation to avoid errors)
        self.move(self.target_pos)
        self.show()
        self.raise_()
        
        # Animate from slightly above
        start_y = max(0, self.target_pos.y() - 50)
        self.animation = QPropertyAnimation(self, b"pos")
        self.animation.setDuration(300)
        self.animation.setStartValue(QPoint(self.target_pos.x(), start_y))
        self.animation.setEndValue(self.target_pos)
        self.animation.setEasingCurve(QEasingCurve.Type.OutBack)
        self.animation.finished.connect(self._focus_input)
        self.animation.start()
    
    def _focus_input(self):
        """Focus the text input after animation"""
        self.text_input.setFocus()
        self.activateWindow()
    
    def hide_with_animation(self):
        """Hide with slide up animation"""
        self._position_at_top_center()  # Ensure positions are set
        
        # Slide up a small distance then hide
        end_y = max(0, self.target_pos.y() - 50)
        self.animation = QPropertyAnimation(self, b"pos")
        self.animation.setDuration(200)
        self.animation.setStartValue(self.pos())
        self.animation.setEndValue(QPoint(self.target_pos.x(), end_y))
        self.animation.setEasingCurve(QEasingCurve.Type.InBack)
        self.animation.finished.connect(self.hide)
        self.animation.start()
    
    def toggle(self):
        """Toggle visibility"""
        if self.isVisible():
            self.hide_with_animation()
            self.cancelled.emit()
        else:
            self.show_with_animation()


# ============================================================
# OVERLAY MANAGER
# ============================================================

class OverlayManager:
    """
    Manages all floating overlays
    
    Provides simple interface for main.py:
    - show_listening() - Win+J pressed
    - hide_listening() - Win+J released
    - show_thinking(text) - Processing
    - show_speaking(text) - JARVIS speaking
    - toggle_text_input() - Win+Y pressed
    - hide_all()
    """
    
    # Signal bridge for text input
    text_input_submitted = None  # Will be connected from main.py
    
    def __init__(self):
        self.spectrum_overlay = FloatingSpectrumOverlay()
        self.mini_popup = MiniStatusPopup()
        self.text_input_popup = FloatingTextInput()
        
        # State
        self.is_listening = False
        self.is_speaking = False
    
    def show_listening(self):
        """Show listening overlay (Win+J pressed)"""
        self.is_listening = True
        self.mini_popup.hide()
        
        self.spectrum_overlay.set_mode("listening")
        self.spectrum_overlay.set_subtitle("")
        self.spectrum_overlay.set_active(True)
        self.spectrum_overlay.show_with_animation()
    
    def hide_listening(self):
        """Hide listening overlay (Win+J released)"""
        self.is_listening = False
        self.spectrum_overlay.set_active(False)
        self.spectrum_overlay.hide_with_animation("right")
    
    def show_thinking(self, text: str = "Thinking"):
        """Show mini thinking popup"""
        self.mini_popup.set_status("🧠", text)
        self.mini_popup.show_with_animation()
    
    def show_executing(self, action: str = "Executing"):
        """Show mini executing popup"""
        self.mini_popup.set_status("⚡", action)
        if not self.mini_popup.isVisible():
            self.mini_popup.show_with_animation()
    
    def hide_thinking(self):
        """Hide mini popup"""
        self.mini_popup.hide_with_animation()
    
    def show_speaking(self, subtitle: str = ""):
        """Show speaking overlay with subtitle"""
        self.is_speaking = True
        self.mini_popup.hide()
        
        self.spectrum_overlay.set_mode("speaking")
        self.spectrum_overlay.set_subtitle(subtitle)
        self.spectrum_overlay.set_active(True)
        self.spectrum_overlay.show_with_animation()
    
    def update_subtitle(self, text: str):
        """Update subtitle while speaking"""
        self.spectrum_overlay.set_subtitle(text)
    
    def update_audio(self, audio_data):
        """Update spectrum with audio data"""
        self.spectrum_overlay.update_audio(audio_data)
    
    def hide_speaking(self):
        """Hide speaking overlay"""
        self.is_speaking = False
        self.spectrum_overlay.set_active(False)
        self.spectrum_overlay.hide_with_animation("right")
    
    def hide_all(self):
        """Hide all overlays"""
        self.is_listening = False
        self.is_speaking = False
        self.spectrum_overlay.hide()
        self.mini_popup.hide()
        self.text_input_popup.hide()
    
    # =============== TEXT INPUT (Win+Y) ===============
    
    def toggle_text_input(self):
        """Toggle text input popup (Win+Y pressed)"""
        self.text_input_popup.toggle()
    
    def show_text_input(self):
        """Show text input popup"""
        self.text_input_popup.show_with_animation()
    
    def hide_text_input(self):
        """Hide text input popup"""
        if self.text_input_popup.isVisible():
            self.text_input_popup.hide_with_animation()
    
    def get_text_input_popup(self) -> FloatingTextInput:
        """Get the text input popup widget (for signal connection)"""
        return self.text_input_popup


# ============================================================
# TEST
# ============================================================

def test_overlay():
    """Test the overlays"""
    app = QApplication(sys.argv)
    
    manager = OverlayManager()
    
    # Connect text input signal for testing
    def on_text_submitted(text):
        print(f"Text submitted: {text}")
        manager.show_thinking("Processing")
        QTimer.singleShot(2000, lambda: (
            manager.hide_thinking(),
            manager.show_speaking(f"Received: {text}")
        ))
        QTimer.singleShot(5000, manager.hide_speaking)
    
    manager.get_text_input_popup().text_submitted.connect(on_text_submitted)
    
    # Test sequence
    def sequence():
        print("Showing text input popup (Win+Y simulation)...")
        manager.toggle_text_input()
        
        QTimer.singleShot(6000, lambda: (
            print("Showing listening overlay..."),
            manager.show_listening()
        ))
        
        QTimer.singleShot(9000, lambda: (
            print("Hiding listening, showing thinking..."),
            manager.hide_listening(),
        ))
        
        QTimer.singleShot(9500, lambda: (
            manager.show_thinking("Processing")
        ))
        
        QTimer.singleShot(11500, lambda: (
            print("Showing speaking overlay..."),
            manager.hide_thinking(),
        ))
        
        QTimer.singleShot(12000, lambda: (
            manager.show_speaking("Baik Boss, saya sudah menemukan file yang Anda cari.")
        ))
        
        QTimer.singleShot(15000, lambda: (
            print("Hiding speaking..."),
            manager.hide_speaking()
        ))
        
        QTimer.singleShot(17000, lambda: (
            print("Test complete!"),
            app.quit()
        ))
    
    QTimer.singleShot(500, sequence)
    
    sys.exit(app.exec())


if __name__ == "__main__":
    test_overlay()
