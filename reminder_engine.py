# ============================================================
# JARVIS OS - Reminder Engine
# Universal Notes & Reminders with Natural Language Dates
# ============================================================

"""
Reminder system that:
1. Stores reminders in JSON
2. Lets Gemini parse natural language dates
3. Checks for due reminders
4. Displays in GUI
"""

import os
import json
from datetime import datetime, timedelta
from typing import Optional, Dict, Any, List
import logging

from config import DEBUG_MODE

# Setup logging
logging.basicConfig(
    level=logging.DEBUG if DEBUG_MODE else logging.INFO,
    format='%(asctime)s - %(name)s - %(levelname)s - %(message)s'
)
logger = logging.getLogger("ReminderEngine")

# Reminders storage file
REMINDERS_FILE = os.path.join(os.path.dirname(__file__), "reminders.json")


# ============================================================
# REMINDER CLASS
# ============================================================

class Reminder:
    """Single reminder item"""
    
    def __init__(
        self,
        id: str,
        message: str,
        due_datetime: datetime,
        created_at: datetime = None,
        is_done: bool = False,
        notified: bool = False,
        recurring: str = None  # "daily", "weekly", "monthly", None
    ):
        self.id = id
        self.message = message
        self.due_datetime = due_datetime
        self.created_at = created_at or datetime.now()
        self.is_done = is_done
        self.notified = notified
        self.recurring = recurring
    
    def to_dict(self) -> dict:
        return {
            "id": self.id,
            "message": self.message,
            "due_datetime": self.due_datetime.isoformat(),
            "created_at": self.created_at.isoformat(),
            "is_done": self.is_done,
            "notified": self.notified,
            "recurring": self.recurring
        }
    
    @classmethod
    def from_dict(cls, data: dict) -> "Reminder":
        return cls(
            id=data["id"],
            message=data["message"],
            due_datetime=datetime.fromisoformat(data["due_datetime"]),
            created_at=datetime.fromisoformat(data["created_at"]),
            is_done=data.get("is_done", False),
            notified=data.get("notified", False),
            recurring=data.get("recurring")
        )
    
    def is_due(self) -> bool:
        """Check if reminder is due"""
        return datetime.now() >= self.due_datetime and not self.is_done
    
    def time_until(self) -> str:
        """Get human-readable time until reminder"""
        delta = self.due_datetime - datetime.now()
        
        if delta.total_seconds() < 0:
            return "Sudah lewat"
        
        days = delta.days
        hours, remainder = divmod(delta.seconds, 3600)
        minutes, _ = divmod(remainder, 60)
        
        if days > 0:
            return f"{days} hari {hours} jam lagi"
        elif hours > 0:
            return f"{hours} jam {minutes} menit lagi"
        else:
            return f"{minutes} menit lagi"


# ============================================================
# REMINDER MANAGER
# ============================================================

class ReminderManager:
    """Manages all reminders"""
    
    _instance = None
    
    def __new__(cls):
        if cls._instance is None:
            cls._instance = super().__new__(cls)
            cls._instance._initialized = False
        return cls._instance
    
    def __init__(self):
        if self._initialized:
            return
        
        self.reminders: List[Reminder] = []
        self._load()
        self._initialized = True
        logger.info(f"📝 ReminderManager initialized with {len(self.reminders)} reminders")
    
    def _load(self):
        """Load reminders from file"""
        try:
            if os.path.exists(REMINDERS_FILE):
                with open(REMINDERS_FILE, 'r', encoding='utf-8') as f:
                    data = json.load(f)
                    self.reminders = [Reminder.from_dict(r) for r in data]
        except Exception as e:
            logger.error(f"Failed to load reminders: {e}")
            self.reminders = []
    
    def _save(self):
        """Save reminders to file"""
        try:
            with open(REMINDERS_FILE, 'w', encoding='utf-8') as f:
                json.dump([r.to_dict() for r in self.reminders], f, indent=2, ensure_ascii=False)
        except Exception as e:
            logger.error(f"Failed to save reminders: {e}")
    
    def add(
        self,
        message: str,
        due_datetime: datetime,
        recurring: str = None
    ) -> Reminder:
        """Add a new reminder"""
        import uuid
        
        reminder = Reminder(
            id=str(uuid.uuid4())[:8],
            message=message,
            due_datetime=due_datetime,
            recurring=recurring
        )
        
        self.reminders.append(reminder)
        self._save()
        
        logger.info(f"📝 Added reminder: {message} at {due_datetime}")
        return reminder
    
    def remove(self, reminder_id: str) -> bool:
        """Remove a reminder by ID"""
        for i, r in enumerate(self.reminders):
            if r.id == reminder_id:
                del self.reminders[i]
                self._save()
                return True
        return False
    
    def mark_done(self, reminder_id: str) -> bool:
        """Mark reminder as done"""
        for r in self.reminders:
            if r.id == reminder_id:
                r.is_done = True
                self._save()
                return True
        return False
    
    def get_due(self) -> List[Reminder]:
        """Get all due reminders that haven't been notified"""
        due = []
        for r in self.reminders:
            if r.is_due() and not r.notified:
                due.append(r)
                r.notified = True
        
        if due:
            self._save()
        
        return due
    
    def get_upcoming(self, days: int = 7) -> List[Reminder]:
        """Get upcoming reminders within N days"""
        now = datetime.now()
        cutoff = now + timedelta(days=days)
        
        upcoming = [
            r for r in self.reminders
            if not r.is_done and now <= r.due_datetime <= cutoff
        ]
        
        return sorted(upcoming, key=lambda x: x.due_datetime)
    
    def get_all_active(self) -> List[Reminder]:
        """Get all active (not done) reminders"""
        return [r for r in self.reminders if not r.is_done]


# ============================================================
# SINGLETON ACCESS
# ============================================================

def get_reminder_manager() -> ReminderManager:
    """Get the singleton ReminderManager instance"""
    return ReminderManager()


# ============================================================
# SKILL FUNCTIONS (for Gemini Function Calling)
# ============================================================

def set_reminder(
    message: str,
    year: int = None,
    month: int = None,
    day: int = None,
    hour: int = None,
    minute: int = None,
    recurring: str = None
) -> Dict[str, Any]:
    """
    Set a reminder/pengingat
    
    Gemini should parse natural language dates and provide:
    - message: The reminder text
    - year, month, day, hour, minute: Date/time components
    - recurring: Optional "daily", "weekly", "monthly"
    
    Examples that Gemini should handle:
    - "minggu depan jumat jam 12" -> calculate the date
    - "3 hari lagi jam 3 sore" -> now + 3 days, 15:00
    - "31 des jam 9 45 malam" -> Dec 31, 21:45
    
    Returns:
        Status dict
    """
    try:
        now = datetime.now()
        
        # Build datetime from components
        due_year = year or now.year
        due_month = month or now.month
        due_day = day or now.day
        due_hour = hour if hour is not None else 9  # Default 9 AM
        due_minute = minute if minute is not None else 0
        
        due_datetime = datetime(due_year, due_month, due_day, due_hour, due_minute)
        
        # If the time is in the past (same day, earlier hour), move to next occurrence
        if due_datetime < now and due_datetime.date() == now.date():
            due_datetime += timedelta(days=1)
        
        manager = get_reminder_manager()
        reminder = manager.add(message, due_datetime, recurring)
        
        formatted_date = due_datetime.strftime("%d %B %Y %H:%M")
        
        return {
            "status": "SUCCESS",
            "message": f"Pengingat berhasil dibuat: '{message}' pada {formatted_date}",
            "id": reminder.id,
            "due": formatted_date,
            "time_until": reminder.time_until()
        }
        
    except Exception as e:
        return {
            "status": "ERROR",
            "error": f"Gagal membuat pengingat: {e}"
        }


def list_reminders(show_all: bool = False) -> Dict[str, Any]:
    """
    List all reminders
    
    Args:
        show_all: If True, show all including done. Default: only active
        
    Returns:
        Status dict with reminder list
    """
    manager = get_reminder_manager()
    
    if show_all:
        reminders = manager.reminders
    else:
        reminders = manager.get_all_active()
    
    if not reminders:
        return {
            "status": "SUCCESS",
            "reminders": [],
            "message": "Tidak ada pengingat aktif"
        }
    
    reminder_list = []
    for r in sorted(reminders, key=lambda x: x.due_datetime):
        reminder_list.append({
            "id": r.id,
            "message": r.message,
            "due": r.due_datetime.strftime("%d %b %Y %H:%M"),
            "time_until": r.time_until(),
            "is_done": r.is_done
        })
    
    return {
        "status": "SUCCESS",
        "reminders": reminder_list,
        "count": len(reminder_list),
        "message": f"Ada {len(reminder_list)} pengingat"
    }


def delete_reminder(reminder_id: str) -> Dict[str, Any]:
    """
    Delete a reminder by ID
    
    Args:
        reminder_id: The reminder ID to delete
        
    Returns:
        Status dict
    """
    manager = get_reminder_manager()
    
    if manager.remove(reminder_id):
        return {
            "status": "SUCCESS",
            "message": f"Pengingat {reminder_id} berhasil dihapus"
        }
    else:
        return {
            "status": "ERROR",
            "error": f"Pengingat dengan ID '{reminder_id}' tidak ditemukan"
        }


def complete_reminder(reminder_id: str) -> Dict[str, Any]:
    """
    Mark a reminder as complete/done
    
    Args:
        reminder_id: The reminder ID to complete
        
    Returns:
        Status dict
    """
    manager = get_reminder_manager()
    
    if manager.mark_done(reminder_id):
        return {
            "status": "SUCCESS",
            "message": f"Pengingat {reminder_id} ditandai selesai"
        }
    else:
        return {
            "status": "ERROR",
            "error": f"Pengingat dengan ID '{reminder_id}' tidak ditemukan"
        }


# ============================================================
# Test function
# ============================================================

if __name__ == "__main__":
    print("Testing Reminder Engine...")
    
    manager = get_reminder_manager()
    
    # Add test reminder
    result = set_reminder(
        message="Test reminder",
        day=28,
        month=12,
        hour=10,
        minute=30
    )
    print(f"Add: {result}")
    
    # List reminders
    result = list_reminders()
    print(f"List: {result}")
