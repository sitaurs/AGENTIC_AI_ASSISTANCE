# ============================================================
# JARVIS OS - Skills Library
# The Hands - Agentic Tool Functions
# ============================================================

"""
Daftar fungsi yang bisa dipanggil oleh Gemini via Function Calling.

Setiap function harus:
1. Accept parameters dari Gemini's function_call
2. Execute the action
3. Return status dict (success/error + details)
"""

import os
import subprocess
import requests
import json
from typing import Optional, Dict, Any, List
from thefuzz import fuzz
import logging

from config import (
    WHATSAPP_API_URL,
    WHATSAPP_API_USER,
    WHATSAPP_API_PASS,
    CONTACTS_PATH,
    SEARCH_PRIORITY_FOLDERS,
    FUZZY_THRESHOLD,
    DEBUG_MODE
)

# WhatsApp API authentication
WHATSAPP_AUTH = (WHATSAPP_API_USER, WHATSAPP_API_PASS)

# Setup logging
logging.basicConfig(
    level=logging.DEBUG if DEBUG_MODE else logging.INFO,
    format='%(asctime)s - %(name)s - %(levelname)s - %(message)s'
)
logger = logging.getLogger("SkillsLibrary")


# ============================================================
# CONTACTS MANAGEMENT
# ============================================================

def load_contacts() -> Dict[str, str]:
    """Load contacts from JSON file"""
    try:
        if os.path.exists(CONTACTS_PATH):
            with open(CONTACTS_PATH, 'r', encoding='utf-8') as f:
                return json.load(f)
    except Exception as e:
        logger.error(f"Failed to load contacts: {e}")
    return {}

def save_contacts(contacts: Dict[str, str]) -> bool:
    """Save contacts to JSON file"""
    try:
        with open(CONTACTS_PATH, 'w', encoding='utf-8') as f:
            json.dump(contacts, f, indent=4, ensure_ascii=False)
        return True
    except Exception as e:
        logger.error(f"Failed to save contacts: {e}")
        return False

CONTACTS = load_contacts()


# ============================================================
# FILE SEARCH
# ============================================================

def search_files(
    keyword: str,
    file_type: str = None,
    max_results: int = 50
) -> Dict[str, Any]:
    """
    Fuzzy search for files in priority folders
    
    Args:
        keyword: Partial/approximate filename
        file_type: Optional extension filter (e.g., "pdf", "docx")
        max_results: Maximum number of results to return
        
    Returns:
        {status, files: [{file, path, score}], message} or {status, error}
    """
    logger.info(f"🔍 Searching for: {keyword} (type: {file_type})")
    
    matches = []
    
    for folder in SEARCH_PRIORITY_FOLDERS:
        if not os.path.exists(folder):
            continue
        
        try:
            for root, dirs, files in os.walk(folder):
                # Skip hidden and system folders
                dirs[:] = [d for d in dirs if not d.startswith('.') and d not in ['node_modules', '__pycache__', '.git']]
                
                for file in files:
                    # Filter by type if specified
                    if file_type:
                        ext = file_type.lower().lstrip('.')
                        if not file.lower().endswith(f".{ext}"):
                            continue
                    
                    # Fuzzy match
                    score = fuzz.token_set_ratio(keyword.lower(), file.lower())
                    
                    if score >= FUZZY_THRESHOLD:
                        matches.append({
                            "file": file,
                            "path": os.path.join(root, file),
                            "score": score
                        })
                        
                        # Early exit for excellent match
                        if score > 95:
                            break
                
        except PermissionError:
            continue
        except Exception as e:
            logger.warning(f"Error searching {folder}: {e}")
            continue
    
    if matches:
        # Sort by score descending
        matches.sort(key=lambda x: x['score'], reverse=True)
        matches = matches[:max_results]
        
        logger.info(f"Found {len(matches)} matches")
        
        return {
            "status": "SUCCESS",
            "files": matches,
            "message": f"Ditemukan {len(matches)} file yang cocok"
        }
    
    return {
        "status": "NOT_FOUND",
        "files": [],
        "error": f"Tidak ditemukan file yang mirip dengan '{keyword}'"
    }


# ============================================================
# REVEAL IN EXPLORER
# ============================================================

def reveal_in_explorer(file_path: str) -> Dict[str, Any]:
    """
    Open Windows Explorer and highlight the file
    
    Args:
        file_path: Full path to the file
        
    Returns:
        Status dict
    """
    file_path = os.path.normpath(file_path)
    
    if os.path.exists(file_path):
        try:
            subprocess.run(f'explorer /select,"{file_path}"', shell=True)
            logger.info(f"📂 Revealed in Explorer: {file_path}")
            
            return {
                "status": "SUCCESS",
                "message": f"File ditampilkan di Explorer: {os.path.basename(file_path)}"
            }
        except Exception as e:
            return {
                "status": "ERROR",
                "error": f"Gagal membuka Explorer: {e}"
            }
    else:
        return {
            "status": "ERROR",
            "error": f"File tidak ditemukan: {file_path}"
        }


def open_folder(folder_path: str) -> Dict[str, Any]:
    """
    Open a folder in Windows Explorer
    
    Args:
        folder_path: Path to folder
        
    Returns:
        Status dict
    """
    folder_path = os.path.normpath(folder_path)
    
    if os.path.isdir(folder_path):
        try:
            subprocess.run(f'explorer "{folder_path}"', shell=True)
            logger.info(f"📂 Opened folder: {folder_path}")
            
            return {
                "status": "SUCCESS",
                "message": f"Folder dibuka: {folder_path}"
            }
        except Exception as e:
            return {
                "status": "ERROR",
                "error": f"Gagal membuka folder: {e}"
            }
    else:
        return {
            "status": "ERROR",
            "error": f"Folder tidak ditemukan: {folder_path}"
        }


# ============================================================
# WHATSAPP (GOWA API)
# ============================================================

def send_whatsapp(
    contact_name: str,
    message: str,
    attachment_path: str = None
) -> Dict[str, Any]:
    """
    Send WhatsApp message via GoWA API
    
    Args:
        contact_name: Name from contacts.json (case-insensitive)
        message: Text message
        attachment_path: Optional file to send
        
    Returns:
        Status dict
    """
    # Lookup contact
    contact_key = contact_name.lower().strip()
    number = None
    
    for name, phone in CONTACTS.items():
        if name.lower() == contact_key or contact_key in name.lower():
            number = phone
            break
    
    if not number:
        available = ", ".join(CONTACTS.keys())
        return {
            "status": "ERROR",
            "error": f"Kontak '{contact_name}' tidak ditemukan. Kontak tersedia: {available}"
        }
    
    try:
        if attachment_path and os.path.exists(attachment_path):
            # Send media
            url = f"{WHATSAPP_API_URL}/send/file"
            
            with open(attachment_path, 'rb') as f:
                files = {'file': (os.path.basename(attachment_path), f)}
                data = {'phone': number, 'caption': message}
                response = requests.post(url, data=data, files=files, timeout=30, auth=WHATSAPP_AUTH)
                
        else:
            # Send text
            url = f"{WHATSAPP_API_URL}/send/message"
            payload = {'phone': number, 'message': message}
            response = requests.post(url, json=payload, timeout=30, auth=WHATSAPP_AUTH)
        
        if response.status_code == 200:
            result = response.json()
            logger.info(f"📱 WhatsApp sent to {contact_name}")
            
            return {
                "status": "SUCCESS",
                "message": f"Pesan berhasil dikirim ke {contact_name}",
                "recipient": contact_name,
                "number": number,
                "message_id": result.get("results", {}).get("message_id")
            }
        else:
            return {
                "status": "ERROR",
                "error": f"API error: {response.status_code} - {response.text}"
            }
            
    except requests.Timeout:
        return {
            "status": "ERROR",
            "error": "WhatsApp API timeout. Pastikan GoWA server berjalan."
        }
    except requests.ConnectionError:
        return {
            "status": "ERROR",
            "error": f"Tidak dapat terhubung ke WhatsApp API di {WHATSAPP_API_URL}. Pastikan GoWA server berjalan."
        }
    except Exception as e:
        return {
            "status": "ERROR",
            "error": str(e)
        }


def get_whatsapp_status() -> Dict[str, Any]:
    """Check WhatsApp connection status"""
    try:
        url = f"{WHATSAPP_API_URL}/app/status"
        response = requests.get(url, timeout=10, auth=WHATSAPP_AUTH)
        
        if response.status_code == 200:
            return response.json()
        else:
            return {"status": "ERROR", "error": f"Status code: {response.status_code}"}
            
    except requests.ConnectionError:
        return {"status": "ERROR", "error": "GoWA server tidak berjalan"}
    except Exception as e:
        return {"status": "ERROR", "error": str(e)}


# ============================================================
# OPEN APPLICATION
# ============================================================

def open_application(app_name: str, url: str = None) -> Dict[str, Any]:
    """
    Open an application by name, or open a URL in browser
    
    Args:
        app_name: Application name (e.g., "Chrome", "Spotify", "Word")
                  Also supports websites like "YouTube", "Google"
        url: Optional URL to open in browser
        
    Returns:
        Status dict
    """
    import webbrowser
    
    app_lower = app_name.lower().strip()
    
    # Handle website names / URLs
    website_urls = {
        "youtube": "https://www.youtube.com",
        "google": "https://www.google.com",
        "gmail": "https://mail.google.com",
        "github": "https://github.com",
        "twitter": "https://twitter.com",
        "facebook": "https://www.facebook.com",
        "instagram": "https://www.instagram.com",
        "whatsapp web": "https://web.whatsapp.com",
        "chatgpt": "https://chat.openai.com",
    }
    
    # Check if it's a website
    if app_lower in website_urls:
        try:
            webbrowser.open(website_urls[app_lower])
            logger.info(f"🌐 Opened website: {app_name}")
            return {
                "status": "SUCCESS",
                "message": f"Membuka {app_name}"
            }
        except Exception as e:
            return {"status": "ERROR", "error": str(e)}
    
    # Check if URL is provided
    if url:
        try:
            if not url.startswith(('http://', 'https://')):
                url = 'https://' + url
            webbrowser.open(url)
            logger.info(f"🌐 Opened URL: {url}")
            return {
                "status": "SUCCESS",
                "message": f"Membuka {url}"
            }
        except Exception as e:
            return {"status": "ERROR", "error": str(e)}
    
    # Try AppOpener first
    try:
        from AppOpener import open as open_app
        
        open_app(app_name, match_closest=True, throw_error=True)
        logger.info(f"🚀 Opened application: {app_name}")
        
        return {
            "status": "SUCCESS",
            "message": f"Membuka {app_name}"
        }
        
    except Exception as e:
        error_msg = str(e)
        
        # Try alternative methods
        alternatives = {
            "chrome": "start chrome",
            "firefox": "start firefox",
            "edge": "start msedge",
            "notepad": "start notepad",
            "calculator": "start calc",
            "explorer": "start explorer",
            "cmd": "start cmd",
            "powershell": "start powershell",
            "spotify": "start spotify:",
            "vscode": "code",
            "vs code": "code",
            "visual studio code": "code",
        }
        
        if app_lower in alternatives:
            try:
                subprocess.run(alternatives[app_lower], shell=True)
                return {
                    "status": "SUCCESS",
                    "message": f"Membuka {app_name}"
                }
            except:
                pass
        
        # Last resort: try as URL
        if "." in app_name or app_name.startswith("www"):
            try:
                url = app_name if app_name.startswith('http') else f'https://{app_name}'
                webbrowser.open(url)
                return {
                    "status": "SUCCESS",
                    "message": f"Membuka {url}"
                }
            except:
                pass
        
        return {
            "status": "ERROR",
            "error": f"Tidak dapat membuka {app_name}: {error_msg}"
        }


def open_chrome_profile(profile_name: str, url: str = None) -> Dict[str, Any]:
    """
    Open Chrome with a specific profile
    
    Args:
        profile_name: Profile name or partial match (e.g., "Muhammad", "Kantor")
        url: Optional URL to open
        
    Returns:
        Status dict
    """
    import os
    
    # Chrome profiles are stored in User Data folder
    chrome_user_data = os.path.expandvars(r"%LOCALAPPDATA%\Google\Chrome\User Data")
    
    # Known profile mappings (from screenshot) - Profile folder names
    # These are the actual folder names in Chrome's User Data directory
    profiles = {}
    
    try:
        # Scan for profile directories
        if os.path.exists(chrome_user_data):
            for folder in os.listdir(chrome_user_data):
                if folder.startswith("Profile ") or folder == "Default":
                    pref_file = os.path.join(chrome_user_data, folder, "Preferences")
                    if os.path.exists(pref_file):
                        try:
                            with open(pref_file, 'r', encoding='utf-8') as f:
                                import json
                                prefs = json.load(f)
                                name = prefs.get("profile", {}).get("name", folder)
                                profiles[name.lower()] = folder
                        except:
                            profiles[folder.lower()] = folder
    except Exception as e:
        logger.warning(f"Could not scan Chrome profiles: {e}")
    
    # Default common profiles (fallback)
    if not profiles:
        profiles = {
            "default": "Default",
            "profile 1": "Profile 1",
            "profile 2": "Profile 2",
        }
    
    # Find matching profile using fuzzy search
    profile_dir = None
    profile_lower = profile_name.lower()
    best_score = 0
    best_match = None
    
    for name, folder in profiles.items():
        # Exact match first
        if profile_lower == name.lower():
            profile_dir = folder
            break
        
        # Substring match
        if profile_lower in name or name in profile_lower:
            profile_dir = folder
            break
        
        # Fuzzy match
        score = fuzz.token_set_ratio(profile_lower, name)
        if score > best_score and score >= 60:  # 60% threshold
            best_score = score
            best_match = folder
    
    # Use fuzzy match if no exact/substring match
    if not profile_dir and best_match:
        profile_dir = best_match
    
    if not profile_dir:
        available = ", ".join(profiles.keys())
        return {
            "status": "ERROR",
            "error": f"Profil '{profile_name}' tidak ditemukan. Profil tersedia: {available}"
        }
    
    # Build Chrome command
    chrome_paths = [
        r"C:\Program Files\Google\Chrome\Application\chrome.exe",
        r"C:\Program Files (x86)\Google\Chrome\Application\chrome.exe",
        os.path.expandvars(r"%LOCALAPPDATA%\Google\Chrome\Application\chrome.exe"),
    ]
    
    chrome_exe = None
    for path in chrome_paths:
        if os.path.exists(path):
            chrome_exe = path
            break
    
    if not chrome_exe:
        # Try using 'start chrome' command
        cmd = f'start chrome --profile-directory="{profile_dir}"'
        if url:
            cmd += f' "{url}"'
    else:
        cmd = f'"{chrome_exe}" --profile-directory="{profile_dir}"'
        if url:
            cmd += f' "{url}"'
    
    try:
        subprocess.run(cmd, shell=True)
        logger.info(f"🌐 Opened Chrome with profile: {profile_name} ({profile_dir})")
        
        msg = f"Membuka Chrome dengan profil {profile_name}"
        if url:
            msg += f" di {url}"
        
        return {
            "status": "SUCCESS",
            "message": msg,
            "profile": profile_dir
        }
    except Exception as e:
        return {
            "status": "ERROR",
            "error": f"Gagal membuka Chrome: {e}"
        }


def close_application(app_name: str) -> Dict[str, Any]:
    """
    Close an application by name
    
    Args:
        app_name: Application name
        
    Returns:
        Status dict
    """
    try:
        from AppOpener import close as close_app
        
        close_app(app_name, match_closest=True, throw_error=True)
        logger.info(f"❌ Closed application: {app_name}")
        
        return {
            "status": "SUCCESS",
            "message": f"Menutup {app_name}"
        }
        
    except Exception as e:
        return {
            "status": "ERROR",
            "error": f"Tidak dapat menutup {app_name}: {e}"
        }


# ============================================================
# SYSTEM CONTROL
# ============================================================

def system_control(command: str) -> Dict[str, Any]:
    """
    Control system functions
    
    Args:
        command: One of: "volume_up", "volume_down", "mute", 
                 "brightness_up", "brightness_down", "screenshot"
                 
    Returns:
        Status dict
    """
    command = command.lower().strip()
    
    try:
        if command == "volume_up":
            # Use nircmd or PowerShell
            try:
                subprocess.run("nircmd changesysvolume 5000", shell=True, check=True)
            except:
                # Fallback to PowerShell
                ps_cmd = "(New-Object -ComObject WScript.Shell).SendKeys([char]175)"
                subprocess.run(["powershell", "-Command", ps_cmd], check=True)
            return {"status": "SUCCESS", "message": "Volume dinaikkan"}
        
        elif command == "volume_down":
            try:
                subprocess.run("nircmd changesysvolume -5000", shell=True, check=True)
            except:
                ps_cmd = "(New-Object -ComObject WScript.Shell).SendKeys([char]174)"
                subprocess.run(["powershell", "-Command", ps_cmd], check=True)
            return {"status": "SUCCESS", "message": "Volume diturunkan"}
        
        elif command == "mute":
            try:
                subprocess.run("nircmd mutesysvolume 2", shell=True, check=True)
            except:
                ps_cmd = "(New-Object -ComObject WScript.Shell).SendKeys([char]173)"
                subprocess.run(["powershell", "-Command", ps_cmd], check=True)
            return {"status": "SUCCESS", "message": "Audio di-mute/unmute"}
        
        elif command == "screenshot":
            import pyautogui
            from datetime import datetime
            
            filename = f"screenshot_{datetime.now().strftime('%Y%m%d_%H%M%S')}.png"
            filepath = os.path.join(os.path.expanduser("~"), "Pictures", filename)
            
            os.makedirs(os.path.dirname(filepath), exist_ok=True)
            pyautogui.screenshot().save(filepath)
            
            return {
                "status": "SUCCESS",
                "message": f"Screenshot disimpan: {filename}",
                "path": filepath
            }
        
        else:
            return {
                "status": "ERROR",
                "error": f"Perintah '{command}' tidak dikenali. Perintah valid: volume_up, volume_down, mute, screenshot"
            }
            
    except Exception as e:
        return {"status": "ERROR", "error": str(e)}


# ============================================================
# WEB SEARCH
# ============================================================

def web_search(query: str, max_results: int = 5) -> Dict[str, Any]:
    """
    Search the web using DuckDuckGo with fallback to browser
    
    Args:
        query: Search query
        max_results: Number of results to return
        
    Returns:
        Status dict with search results
    """
    logger.info(f"🔍 Web searching: {query}")
    
    # Method 1: Try DuckDuckGo API
    try:
        from duckduckgo_search import DDGS
        
        with DDGS() as ddgs:
            results = list(ddgs.text(query, max_results=max_results))
        
        if results:
            formatted = []
            for r in results:
                formatted.append({
                    "title": r.get("title", ""),
                    "url": r.get("href", ""),
                    "snippet": r.get("body", "")
                })
            
            logger.info(f"Found {len(formatted)} results via DDG")
            return {
                "status": "SUCCESS",
                "results": formatted,
                "message": f"Ditemukan {len(formatted)} hasil untuk '{query}'"
            }
    except Exception as e:
        logger.warning(f"DuckDuckGo search failed: {e}")
    
    # Method 2: Fallback - open browser with search
    try:
        import webbrowser
        import urllib.parse
        
        # Use Google search in browser as fallback
        search_url = f"https://www.google.com/search?q={urllib.parse.quote(query)}"
        webbrowser.open(search_url)
        
        logger.info(f"Opened browser search: {search_url}")
        return {
            "status": "SUCCESS",
            "results": [],
            "message": f"Membuka pencarian di browser untuk '{query}'",
            "browser_opened": True
        }
    except Exception as e:
        logger.error(f"Browser fallback failed: {e}")
    
    return {
        "status": "ERROR",
        "error": f"Gagal mencari '{query}'. Coba buka browser manual."
    }


def open_url(url: str) -> Dict[str, Any]:
    """
    Open a URL in the default browser
    
    Args:
        url: URL to open
        
    Returns:
        Status dict
    """
    try:
        import webbrowser
        
        # Ensure URL has protocol
        if not url.startswith(('http://', 'https://')):
            url = 'https://' + url
        
        webbrowser.open(url)
        logger.info(f"🌐 Opened URL: {url}")
        
        return {
            "status": "SUCCESS",
            "message": f"Membuka {url}"
        }
    except Exception as e:
        return {
            "status": "ERROR",
            "error": f"Gagal membuka URL: {e}"
        }


# ============================================================
# UTILITY FUNCTIONS
# ============================================================

def add_contact(name: str, phone: str) -> Dict[str, Any]:
    """
    Add a new contact
    
    Args:
        name: Contact name
        phone: Phone number (with country code, e.g., 628xxx)
        
    Returns:
        Status dict
    """
    global CONTACTS
    
    # Clean phone number
    phone = phone.strip().replace("+", "").replace("-", "").replace(" ", "")
    if phone.startswith("0"):
        phone = "62" + phone[1:]
    
    CONTACTS[name.lower()] = phone
    
    if save_contacts(CONTACTS):
        return {
            "status": "SUCCESS",
            "message": f"Kontak '{name}' berhasil ditambahkan"
        }
    else:
        return {
            "status": "ERROR",
            "error": "Gagal menyimpan kontak"
        }


def list_contacts() -> Dict[str, Any]:
    """List all saved contacts"""
    return {
        "status": "SUCCESS",
        "contacts": CONTACTS,
        "count": len(CONTACTS)
    }


# ============================================================
# SKILL REGISTRY
# ============================================================

# Import reminder functions
from reminder_engine import set_reminder, list_reminders, delete_reminder, complete_reminder

# Map of skill name to function
SKILLS = {
    "search_files": search_files,
    "reveal_in_explorer": reveal_in_explorer,
    "open_folder": open_folder,
    "send_whatsapp": send_whatsapp,
    "open_application": open_application,
    "open_chrome_profile": open_chrome_profile,
    "close_application": close_application,
    "system_control": system_control,
    "web_search": web_search,
    "open_url": open_url,
    "add_contact": add_contact,
    "list_contacts": list_contacts,
    # Reminder skills
    "set_reminder": set_reminder,
    "list_reminders": list_reminders,
    "delete_reminder": delete_reminder,
    "complete_reminder": complete_reminder,
}


def execute_skill(skill_name: str, args: Dict[str, Any]) -> Dict[str, Any]:
    """
    Execute a skill by name
    
    Args:
        skill_name: Name of the skill function
        args: Arguments to pass to the function
        
    Returns:
        Result from the skill function
    """
    if skill_name in SKILLS:
        try:
            return SKILLS[skill_name](**args)
        except Exception as e:
            logger.error(f"Skill execution error: {skill_name} - {e}")
            return {"status": "ERROR", "error": str(e)}
    else:
        return {
            "status": "ERROR",
            "error": f"Skill '{skill_name}' tidak ditemukan"
        }


# ============================================================
# Test function
# ============================================================

def test_skills():
    """Test Skills Library"""
    print("=" * 50)
    print("Testing Skills Library")
    print("=" * 50)
    
    # Test file search
    print("\n🔍 Testing file search...")
    result = search_files("python", file_type="py")
    print(f"  Status: {result['status']}")
    if result.get('files'):
        for f in result['files'][:3]:
            print(f"  - {f['file']} (score: {f['score']})")
    
    # Test open application
    print("\n🚀 Testing open application...")
    result = open_application("notepad")
    print(f"  Result: {result}")
    
    # Test system control
    print("\n🔊 Testing system control...")
    result = system_control("volume_up")
    print(f"  Result: {result}")
    
    # Test contacts
    print("\n📇 Testing contacts...")
    result = list_contacts()
    print(f"  Contacts: {result}")
    
    # Test WhatsApp status
    print("\n📱 Testing WhatsApp status...")
    result = get_whatsapp_status()
    print(f"  Status: {result}")
    
    print("\n✅ Skills Library test complete!")


if __name__ == "__main__":
    test_skills()
