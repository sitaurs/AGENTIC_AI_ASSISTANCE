# ============================================================
# JARVIS OS - Tools Configuration
# Function Declarations for Gemini Native Function Calling
# ============================================================

"""
These definitions tell Gemini what tools are available
and how to call them (parameter types, descriptions).

Format: OpenAPI-compatible JSON schema
"""

from google.genai import types


# ============================================================
# FUNCTION DECLARATIONS
# ============================================================

FUNCTION_DECLARATIONS = [
    # ============ FILE SEARCH ============
    {
        "name": "search_files",
        "description": "Mencari file di komputer berdasarkan nama (mendukung pencarian samar/fuzzy). Gunakan ini ketika user ingin mencari file.",
        "parameters": {
            "type": "object",
            "properties": {
                "keyword": {
                    "type": "string",
                    "description": "Nama file yang dicari (bisa tidak lengkap, contoh: 'skripsi' akan menemukan 'skripsi_bab1.docx')"
                },
                "file_type": {
                    "type": "string",
                    "description": "Ekstensi file (opsional). Contoh: pdf, docx, xlsx, py, jpg"
                }
            },
            "required": ["keyword"]
        }
    },
    
    # ============ REVEAL IN EXPLORER ============
    {
        "name": "reveal_in_explorer",
        "description": "Membuka Windows Explorer dan menyorot (highlight) file tertentu. Gunakan setelah file ditemukan.",
        "parameters": {
            "type": "object",
            "properties": {
                "file_path": {
                    "type": "string",
                    "description": "Path lengkap ke file yang akan dibuka di Explorer"
                }
            },
            "required": ["file_path"]
        }
    },
    
    # ============ OPEN FOLDER ============
    {
        "name": "open_folder",
        "description": "Membuka folder di Windows Explorer.",
        "parameters": {
            "type": "object",
            "properties": {
                "folder_path": {
                    "type": "string",
                    "description": "Path lengkap ke folder yang akan dibuka"
                }
            },
            "required": ["folder_path"]
        }
    },
    
    # ============ WHATSAPP ============
    {
        "name": "send_whatsapp",
        "description": "Mengirim pesan WhatsApp ke kontak. Kontak harus sudah tersimpan di daftar kontak.",
        "parameters": {
            "type": "object",
            "properties": {
                "contact_name": {
                    "type": "string",
                    "description": "Nama kontak (harus ada di daftar kontak, contoh: 'bos', 'dosen')"
                },
                "message": {
                    "type": "string",
                    "description": "Isi pesan yang akan dikirim"
                },
                "attachment_path": {
                    "type": "string",
                    "description": "Path ke file yang ingin dilampirkan (opsional)"
                }
            },
            "required": ["contact_name", "message"]
        }
    },
    
    # ============ OPEN APPLICATION ============
    {
        "name": "open_application",
        "description": "Membuka aplikasi di komputer. Contoh: Chrome, Spotify, Word, Excel, Notepad, Calculator",
        "parameters": {
            "type": "object",
            "properties": {
                "app_name": {
                    "type": "string",
                    "description": "Nama aplikasi yang akan dibuka"
                }
            },
            "required": ["app_name"]
        }
    },
    
    # ============ CLOSE APPLICATION ============
    {
        "name": "close_application",
        "description": "Menutup aplikasi yang sedang berjalan.",
        "parameters": {
            "type": "object",
            "properties": {
                "app_name": {
                    "type": "string",
                    "description": "Nama aplikasi yang akan ditutup"
                }
            },
            "required": ["app_name"]
        }
    },
    
    # ============ SYSTEM CONTROL ============
    {
        "name": "system_control",
        "description": "Mengontrol fungsi sistem seperti volume dan screenshot.",
        "parameters": {
            "type": "object",
            "properties": {
                "command": {
                    "type": "string",
                    "enum": ["volume_up", "volume_down", "mute", "screenshot"],
                    "description": "Perintah kontrol sistem: volume_up (naikkan volume), volume_down (turunkan volume), mute (bisukan), screenshot (ambil tangkapan layar)"
                }
            },
            "required": ["command"]
        }
    },
    
    # ============ WEB SEARCH ============
    {
        "name": "web_search",
        "description": "Mencari informasi di internet menggunakan DuckDuckGo. Gunakan untuk pertanyaan tentang fakta terkini atau informasi yang tidak kamu ketahui.",
        "parameters": {
            "type": "object",
            "properties": {
                "query": {
                    "type": "string",
                    "description": "Query pencarian"
                },
                "max_results": {
                    "type": "integer",
                    "description": "Jumlah hasil maksimal (default: 5)"
                }
            },
            "required": ["query"]
        }
    },
    
    # ============ ADD CONTACT ============
    {
        "name": "add_contact",
        "description": "Menambahkan kontak baru ke daftar kontak WhatsApp.",
        "parameters": {
            "type": "object",
            "properties": {
                "name": {
                    "type": "string",
                    "description": "Nama kontak (akan disimpan dalam lowercase)"
                },
                "phone": {
                    "type": "string",
                    "description": "Nomor telepon dengan kode negara (contoh: 628123456789)"
                }
            },
            "required": ["name", "phone"]
        }
    },
    
    # ============ LIST CONTACTS ============
    {
        "name": "list_contacts",
        "description": "Menampilkan semua kontak yang tersimpan.",
        "parameters": {
            "type": "object",
            "properties": {}
        }
    },
    
    # ============ OPEN CHROME PROFILE ============
    {
        "name": "open_chrome_profile",
        "description": "Membuka Chrome dengan profil pengguna tertentu. Gunakan ini jika user punya banyak profil Chrome dan ingin membuka profil spesifik.",
        "parameters": {
            "type": "object",
            "properties": {
                "profile_name": {
                    "type": "string",
                    "description": "Nama profil Chrome (contoh: 'Muhammad Fakhri', 'Kantor', 'Personal')"
                },
                "url": {
                    "type": "string",
                    "description": "URL yang ingin dibuka (opsional)"
                }
            },
            "required": ["profile_name"]
        }
    },
    
    # ============ OPEN URL ============
    {
        "name": "open_url",
        "description": "Membuka URL di browser default.",
        "parameters": {
            "type": "object",
            "properties": {
                "url": {
                    "type": "string",
                    "description": "URL yang akan dibuka (contoh: 'google.com', 'https://youtube.com')"
                }
            },
            "required": ["url"]
        }
    },
    
    # ============ SET REMINDER ============
    {
        "name": "set_reminder",
        "description": "Membuat pengingat/reminder. PENTING: Parse tanggal natural language ke komponen numerik. Contoh: 'minggu depan jumat jam 12' hitung tanggalnya, '3 hari lagi jam 3 sore' = now+3 days hour=15.",
        "parameters": {
            "type": "object",
            "properties": {
                "message": {
                    "type": "string",
                    "description": "Pesan pengingat"
                },
                "year": {
                    "type": "integer",
                    "description": "Tahun (default: tahun ini)"
                },
                "month": {
                    "type": "integer",
                    "description": "Bulan (1-12)"
                },
                "day": {
                    "type": "integer",
                    "description": "Tanggal (1-31)"
                },
                "hour": {
                    "type": "integer",
                    "description": "Jam (0-23, contoh: 15 untuk jam 3 sore)"
                },
                "minute": {
                    "type": "integer",
                    "description": "Menit (0-59)"
                },
                "recurring": {
                    "type": "string",
                    "description": "Pengulangan: 'daily', 'weekly', 'monthly' (opsional)"
                }
            },
            "required": ["message", "day", "hour"]
        }
    },
    
    # ============ LIST REMINDERS ============
    {
        "name": "list_reminders",
        "description": "Menampilkan semua pengingat yang aktif.",
        "parameters": {
            "type": "object",
            "properties": {
                "show_all": {
                    "type": "boolean",
                    "description": "Jika true, tampilkan juga yang sudah selesai"
                }
            }
        }
    },
    
    # ============ DELETE REMINDER ============
    {
        "name": "delete_reminder",
        "description": "Menghapus pengingat berdasarkan ID.",
        "parameters": {
            "type": "object",
            "properties": {
                "reminder_id": {
                    "type": "string",
                    "description": "ID pengingat yang akan dihapus"
                }
            },
            "required": ["reminder_id"]
        }
    },
    
    # ============ COMPLETE REMINDER ============
    {
        "name": "complete_reminder",
        "description": "Menandai pengingat sebagai selesai.",
        "parameters": {
            "type": "object",
            "properties": {
                "reminder_id": {
                    "type": "string",
                    "description": "ID pengingat yang sudah selesai"
                }
            },
            "required": ["reminder_id"]
        }
    }
]


# ============================================================
# TOOLS DEFINITION (for Gemini API)
# ============================================================

def get_tools_definition():
    """
    Get tools definition in Gemini API format
    
    Returns:
        List of Tool objects for Gemini
    """
    return [types.Tool(function_declarations=FUNCTION_DECLARATIONS)]


def get_function_names() -> list:
    """Get list of available function names"""
    return [f["name"] for f in FUNCTION_DECLARATIONS]


def get_function_description(name: str) -> str:
    """Get description for a specific function"""
    for f in FUNCTION_DECLARATIONS:
        if f["name"] == name:
            return f["description"]
    return ""


# ============================================================
# Test
# ============================================================

if __name__ == "__main__":
    print("Available Tools:")
    print("=" * 50)
    
    for func in FUNCTION_DECLARATIONS:
        print(f"\n📌 {func['name']}")
        print(f"   {func['description'][:60]}...")
        
        params = func.get("parameters", {}).get("properties", {})
        required = func.get("parameters", {}).get("required", [])
        
        if params:
            print("   Parameters:")
            for p, details in params.items():
                req = "*" if p in required else ""
                print(f"     - {p}{req}: {details.get('type', 'any')}")
