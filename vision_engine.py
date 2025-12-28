# ============================================================
# JARVIS OS - Vision Engine
# The God Eye - Screen Capture & Vision Processing
# ============================================================

"""
Features:
- Full screen capture
- Resize for token efficiency
- Convert to Gemini-compatible format
- Vision trigger detection
"""

import pyautogui
from PIL import Image
import io
from typing import Optional, Tuple
import logging

from config import (
    VISION_MAX_WIDTH,
    VISION_TRIGGERS,
    DEBUG_MODE
)

# Setup logging
logging.basicConfig(
    level=logging.DEBUG if DEBUG_MODE else logging.INFO,
    format='%(asctime)s - %(name)s - %(levelname)s - %(message)s'
)
logger = logging.getLogger("VisionEngine")


class VisionEngine:
    """
    Vision Engine untuk JARVIS OS
    
    Mengambil screenshot layar dan memproses
    untuk dikirim ke Gemini multimodal.
    """
    
    def __init__(self):
        """Initialize Vision Engine"""
        self.max_width = VISION_MAX_WIDTH
        self.triggers = [t.lower() for t in VISION_TRIGGERS]
        
        # Get screen info
        screen_size = pyautogui.size()
        logger.info(f"VisionEngine initialized. Screen size: {screen_size}")
    
    def capture(self, max_width: int = None) -> bytes:
        """
        Capture current screen and prepare for Gemini
        
        Args:
            max_width: Max width to resize (saves tokens)
            
        Returns:
            Image bytes (PNG format) ready for Gemini API
        """
        if max_width is None:
            max_width = self.max_width
        
        try:
            # Capture screenshot
            screenshot = pyautogui.screenshot()
            
            # Resize if too large
            if screenshot.width > max_width:
                ratio = max_width / screenshot.width
                new_height = int(screenshot.height * ratio)
                screenshot = screenshot.resize(
                    (max_width, new_height),
                    Image.Resampling.LANCZOS
                )
                logger.debug(f"Screenshot resized to {max_width}x{new_height}")
            
            # Convert to bytes
            buffer = io.BytesIO()
            screenshot.save(buffer, format='PNG', optimize=True)
            image_bytes = buffer.getvalue()
            
            logger.info(f"📸 Screenshot captured: {len(image_bytes)} bytes")
            return image_bytes
            
        except Exception as e:
            logger.error(f"Failed to capture screen: {e}")
            return None
    
    def capture_region(
        self,
        x: int,
        y: int,
        width: int,
        height: int
    ) -> bytes:
        """
        Capture specific region of screen
        
        Args:
            x, y: Top-left corner
            width, height: Region size
            
        Returns:
            Image bytes
        """
        try:
            screenshot = pyautogui.screenshot(region=(x, y, width, height))
            
            buffer = io.BytesIO()
            screenshot.save(buffer, format='PNG', optimize=True)
            image_bytes = buffer.getvalue()
            
            logger.info(f"📸 Region captured: {width}x{height} at ({x},{y})")
            return image_bytes
            
        except Exception as e:
            logger.error(f"Failed to capture region: {e}")
            return None
    
    def capture_window(self, window_title: str = None) -> bytes:
        """
        Capture specific window (if pygetwindow available)
        
        Args:
            window_title: Partial window title to match
            
        Returns:
            Image bytes
        """
        try:
            import pygetwindow as gw
            
            if window_title:
                windows = gw.getWindowsWithTitle(window_title)
                if windows:
                    window = windows[0]
                    # Get window region
                    return self.capture_region(
                        window.left, window.top,
                        window.width, window.height
                    )
            
            # Fallback to full screen
            return self.capture()
            
        except ImportError:
            logger.warning("pygetwindow not available, capturing full screen")
            return self.capture()
        except Exception as e:
            logger.error(f"Failed to capture window: {e}")
            return self.capture()
    
    def should_capture(self, text: str) -> bool:
        """
        Check if user text triggers vision mode
        
        Args:
            text: User input text
            
        Returns:
            True if vision should be activated
        """
        text_lower = text.lower()
        triggered = any(trigger in text_lower for trigger in self.triggers)
        
        if triggered:
            logger.debug(f"Vision trigger detected in: {text[:50]}...")
        
        return triggered
    
    def get_screen_info(self) -> dict:
        """Get screen information"""
        size = pyautogui.size()
        return {
            "width": size.width,
            "height": size.height
        }
    
    def save_screenshot(self, filepath: str) -> bool:
        """
        Save screenshot to file
        
        Args:
            filepath: Path to save the screenshot
            
        Returns:
            True if successful
        """
        try:
            screenshot = pyautogui.screenshot()
            screenshot.save(filepath)
            logger.info(f"Screenshot saved to: {filepath}")
            return True
        except Exception as e:
            logger.error(f"Failed to save screenshot: {e}")
            return False


# ============================================================
# Singleton instance
# ============================================================

_vision_instance: Optional[VisionEngine] = None

def get_vision() -> VisionEngine:
    """Get or create singleton VisionEngine instance"""
    global _vision_instance
    
    if _vision_instance is None:
        _vision_instance = VisionEngine()
    
    return _vision_instance


# ============================================================
# Convenience functions
# ============================================================

def capture_screen(max_width: int = None) -> bytes:
    """Capture screen (convenience function)"""
    return get_vision().capture(max_width)


def detect_vision_trigger(text: str) -> bool:
    """Check if text triggers vision mode (convenience function)"""
    return get_vision().should_capture(text)


# ============================================================
# Test function
# ============================================================

def test_vision():
    """Test Vision Engine"""
    print("=" * 50)
    print("Testing Vision Engine")
    print("=" * 50)
    
    vision = get_vision()
    
    # Get screen info
    info = vision.get_screen_info()
    print(f"\n📺 Screen: {info['width']}x{info['height']}")
    
    # Test trigger detection
    print("\n🔍 Testing triggers...")
    tests = [
        "Jarvis, lihat layar ini",
        "Jelaskan error ini",
        "Apa kabar?",
        "Look at this screen",
        "Buka Google Chrome"
    ]
    
    for text in tests:
        triggered = vision.should_capture(text)
        status = "✅ TRIGGER" if triggered else "❌ no trigger"
        print(f"  '{text}' -> {status}")
    
    # Test capture
    print("\n📸 Capturing screenshot...")
    image_bytes = vision.capture()
    if image_bytes:
        print(f"  Captured: {len(image_bytes):,} bytes")
        
        # Save test screenshot
        vision.save_screenshot("test_screenshot.png")
        print("  Saved to: test_screenshot.png")
    else:
        print("  ❌ Capture failed")
    
    print("\n✅ Vision Engine test complete!")


if __name__ == "__main__":
    test_vision()
