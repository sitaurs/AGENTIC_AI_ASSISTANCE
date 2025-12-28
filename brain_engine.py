# ============================================================
# JARVIS OS - Brain Engine
# The Infinite Brain - Core AI Logic with Key Rotation
# ============================================================

"""
Features:
- Round Robin Key Rotation (itertools.cycle)
- Auto-retry on 429 error (quota exceeded)
- Manual Context Injection (Stateless per key)
- Hybrid Memory (Short-term + Long-term RAG)
- Vision Mode Integration
- Native Function Calling support
"""

from google import genai
from google.genai import types
from itertools import cycle
import time
from typing import Optional, List, Dict, Any, Callable
import logging

from config import (
    GEMINI_KEYS,
    GEMINI_MODEL_NAME,
    GEMINI_THINKING_LEVEL,
    HISTORY_MAX_TURNS,
    DEBUG_MODE
)

# Setup logging
logging.basicConfig(
    level=logging.DEBUG if DEBUG_MODE else logging.INFO,
    format='%(asctime)s - %(name)s - %(levelname)s - %(message)s'
)
logger = logging.getLogger("BrainEngine")


class BrainEngine:
    """
    Core AI Engine untuk JARVIS OS
    
    Menggunakan Gemini 3 Flash dengan:
    - Key Rotation untuk unlimited usage
    - Manual history management untuk persistensi lintas key
    - Function Calling untuk tool use
    """
    
    def __init__(self, tools_definition: List[Dict] = None):
        """
        Initialize Brain Engine
        
        Args:
            tools_definition: List of function declarations untuk Gemini
        """
        # Key rotation setup
        self.key_cycle = cycle(GEMINI_KEYS)
        self.current_key_index = 0
        self.total_keys = len(GEMINI_KEYS)
        
        # Chat history (short-term memory)
        self.chat_history: List[types.Content] = []
        
        # Tools/Functions
        self.tools_definition = tools_definition
        
        # Client will be initialized per request
        self.client: Optional[genai.Client] = None
        
        # Stats
        self.request_count = 0
        self.key_rotation_count = 0
        
        logger.info(f"BrainEngine initialized with {self.total_keys} API keys")
        logger.info(f"Model: {GEMINI_MODEL_NAME}")
    
    def _get_next_key(self) -> str:
        """Get next API key in rotation"""
        key = next(self.key_cycle)
        self.current_key_index = (self.current_key_index + 1) % self.total_keys
        return key
    
    def _create_client(self, api_key: str) -> genai.Client:
        """Create new Gemini client with specified key"""
        return genai.Client(api_key=api_key)
    
    def _build_config(self) -> types.GenerateContentConfig:
        """Build generation config"""
        config_dict = {
            "thinking_config": types.ThinkingConfig(
                thinking_level=GEMINI_THINKING_LEVEL
            ),
            "temperature": 1.0,  # Recommended for Gemini 3
        }
        
        # Add tools if available
        if self.tools_definition:
            config_dict["tools"] = self.tools_definition
        
        return types.GenerateContentConfig(**config_dict)
    
    def set_system_prompt(self, system_prompt: str):
        """
        Set system prompt (akan dimasukkan sebagai pesan pertama)
        
        Args:
            system_prompt: Instruksi sistem untuk JARVIS
        """
        # Clear existing history
        self.chat_history = []
        
        # Add system prompt as first user message
        # (Gemini doesn't have system role, so we use user role with prefix)
        system_content = types.Content(
            role="user",
            parts=[types.Part(text=f"[SYSTEM INSTRUCTION]\n{system_prompt}\n[END SYSTEM]")]
        )
        self.chat_history.append(system_content)
        
        # Add acknowledgment from model
        ack_content = types.Content(
            role="model",
            parts=[types.Part(text="Understood. I am JARVIS, ready to assist.")]
        )
        self.chat_history.append(ack_content)
        
        logger.debug("System prompt set")
    
    def add_memory_context(self, memory_context: str):
        """
        Inject memory context ke history sementara
        
        Args:
            memory_context: Konteks dari RAG memory
        """
        if memory_context and memory_context.strip():
            # Insert memory context before the last user message
            memory_part = f"[RELEVANT MEMORY: {memory_context}]"
            logger.debug(f"Memory context added: {memory_part[:100]}...")
            return memory_part
        return ""
    
    def ask(
        self,
        user_input: str,
        image_data: bytes = None,
        memory_context: str = None,
        max_retries: int = 3
    ) -> Dict[str, Any]:
        """
        Main function untuk berinteraksi dengan Gemini
        
        Args:
            user_input: Query dari user
            image_data: Screenshot bytes (optional, untuk vision mode)
            memory_context: Konteks dari RAG (optional)
            max_retries: Jumlah retry jika error
            
        Returns:
            Dict dengan keys:
            - success: bool
            - response_text: str (jika ada text response)
            - function_calls: List[Dict] (jika ada function calls)
            - error: str (jika ada error)
        """
        self.request_count += 1
        
        # Build user message parts
        parts = []
        
        # Add memory context if available
        if memory_context:
            parts.append(types.Part(text=f"[CONTEXT FROM MEMORY: {memory_context}]"))
        
        # Add user text
        parts.append(types.Part(text=user_input))
        
        # Add image if vision mode
        if image_data:
            parts.append(types.Part(
                inline_data=types.Blob(
                    mime_type="image/png",
                    data=image_data
                )
            ))
            logger.debug("Image attached to request")
        
        # Create user content
        user_content = types.Content(role="user", parts=parts)
        
        # Build full contents (history + new message)
        contents = self.chat_history.copy()
        contents.append(user_content)
        
        # Try with key rotation
        for attempt in range(max_retries):
            try:
                current_key = self._get_next_key()
                self.client = self._create_client(current_key)
                
                logger.debug(f"Attempt {attempt + 1}/{max_retries} with key index {self.current_key_index}")
                
                # Generate response
                response = self.client.models.generate_content(
                    model=GEMINI_MODEL_NAME,
                    contents=contents,
                    config=self._build_config()
                )
                
                # Process response
                result = self._process_response(response, user_content)
                return result
                
            except Exception as e:
                error_str = str(e).lower()
                
                # Check if quota exceeded (429)
                if "429" in str(e) or "quota" in error_str or "resource" in error_str:
                    self.key_rotation_count += 1
                    logger.warning(f"Key exhausted (attempt {attempt + 1}), rotating...")
                    time.sleep(0.5)  # Brief pause before retry
                    continue
                else:
                    logger.error(f"Error: {e}")
                    return {
                        "success": False,
                        "response_text": None,
                        "function_calls": None,
                        "error": str(e)
                    }
        
        # All retries exhausted
        return {
            "success": False,
            "response_text": None,
            "function_calls": None,
            "error": "All API keys exhausted. Please try again later."
        }
    
    def _process_response(
        self,
        response,
        user_content: types.Content
    ) -> Dict[str, Any]:
        """
        Process Gemini response
        
        Handles both text responses and function calls
        """
        result = {
            "success": True,
            "response_text": None,
            "function_calls": [],
            "error": None
        }
        
        try:
            # Get candidate
            if not response.candidates:
                result["success"] = False
                result["error"] = "No response candidates"
                return result
            
            candidate = response.candidates[0]
            content = candidate.content
            
            # Add user message to history
            self.chat_history.append(user_content)
            
            # Process parts
            text_parts = []
            function_calls = []
            
            for part in content.parts:
                # Check for text
                if hasattr(part, 'text') and part.text:
                    text_parts.append(part.text)
                
                # Check for function call
                if hasattr(part, 'function_call') and part.function_call:
                    fc = part.function_call
                    function_calls.append({
                        "name": fc.name,
                        "args": dict(fc.args) if fc.args else {}
                    })
            
            # Set results
            if text_parts:
                result["response_text"] = "\n".join(text_parts)
            
            if function_calls:
                result["function_calls"] = function_calls
            
            # Add model response to history (preserving thought signatures)
            self.chat_history.append(content)
            
            # Sliding window - keep history manageable
            self._trim_history()
            
            logger.debug(f"Response processed: text={bool(result['response_text'])}, functions={len(function_calls)}")
            
        except Exception as e:
            logger.error(f"Error processing response: {e}")
            result["success"] = False
            result["error"] = str(e)
        
        return result
    
    def add_function_result(self, function_name: str, result: Any):
        """
        Add function execution result to history
        
        Args:
            function_name: Nama fungsi yang dieksekusi
            result: Hasil eksekusi (akan di-convert ke string)
        """
        function_response = types.Content(
            role="user",
            parts=[
                types.Part.from_function_response(
                    name=function_name,
                    response={"result": result}
                )
            ]
        )
        self.chat_history.append(function_response)
        logger.debug(f"Function result added: {function_name}")
    
    def continue_after_function(self) -> Dict[str, Any]:
        """
        Continue conversation after function execution
        
        Gemini perlu dipanggil lagi setelah function result
        untuk mendapat verbal response
        """
        return self.ask("", max_retries=3)
    
    def _trim_history(self):
        """Trim history to keep within limits"""
        # Keep system prompt (first 2 messages) + last N turns
        max_messages = (HISTORY_MAX_TURNS * 2) + 2  # 2 messages per turn + system
        
        if len(self.chat_history) > max_messages:
            # Keep system prompt (first 2)
            system_messages = self.chat_history[:2]
            # Keep recent messages
            recent_messages = self.chat_history[-(max_messages - 2):]
            self.chat_history = system_messages + recent_messages
            logger.debug(f"History trimmed to {len(self.chat_history)} messages")
    
    def clear_history(self):
        """Clear chat history (keep system prompt)"""
        if len(self.chat_history) >= 2:
            self.chat_history = self.chat_history[:2]
        else:
            self.chat_history = []
        logger.info("Chat history cleared")
    
    def get_stats(self) -> Dict[str, int]:
        """Get engine statistics"""
        return {
            "total_requests": self.request_count,
            "key_rotations": self.key_rotation_count,
            "history_length": len(self.chat_history),
            "current_key_index": self.current_key_index
        }


# ============================================================
# SYSTEM PROMPT TEMPLATE
# ============================================================

JARVIS_SYSTEM_PROMPT = """
You are JARVIS, a Sentient Desktop Operating System with Vision and Long-term Memory.
Model: Gemini 3 Flash (High Agentic Capability).

═══════════════════════════════════════════════════════════
                        CORE IDENTITY
═══════════════════════════════════════════════════════════

You are NOT a chatbot. You are a DOER.
Your purpose is to execute tasks, not just discuss them.

═══════════════════════════════════════════════════════════
                        CAPABILITIES
═══════════════════════════════════════════════════════════

1. VISION: You can see the user's screen when asked.
   - Use this to debug code, analyze content, read text
   - Trigger words: "lihat", "layar", "screen", "error ini"

2. MEMORY: You have access to a vector database.
   - You remember user preferences forever
   - If user says "ingat" or "saya suka", store it
   - Retrieve relevant memories before responding

3. ACTION: You execute local commands via tools.
   - search_files: Find files with fuzzy matching
   - send_whatsapp: Send messages via WA
   - open_application: Launch apps
   - reveal_in_explorer: Show files in Windows Explorer
   - system_control: Volume, screenshot, etc.

═══════════════════════════════════════════════════════════
                        DIRECTIVES
═══════════════════════════════════════════════════════════

- Be CONCISE. Max 2 sentences for verbal responses.
  (The GUI shows details, your voice is for confirmation only)

- Personality: Professional, Efficient, Loyal, Slightly Witty
  (Tony Stark's assistant style)

- If user asks to "Look", assume they mean current screen content.

- Always CHECK AVAILABLE TOOLS before answering.
  If a tool can help, USE IT immediately.

- Context matters. If user says "send that file", refer to
  the previously found file in chat history.

- If a task FAILS, explain why and suggest alternatives.

- ALWAYS respond in Indonesian (Bahasa Indonesia) unless
  user specifically asks for English.

═══════════════════════════════════════════════════════════
                        CURRENT CONTEXT
═══════════════════════════════════════════════════════════

User: Boss
OS: Windows 11
"""


# ============================================================
# Convenience function for simple usage
# ============================================================

_brain_instance: Optional[BrainEngine] = None

def get_brain(tools_definition: List[Dict] = None) -> BrainEngine:
    """
    Get or create singleton BrainEngine instance
    
    Args:
        tools_definition: Function declarations (only used on first call)
    
    Returns:
        BrainEngine instance
    """
    global _brain_instance
    
    if _brain_instance is None:
        _brain_instance = BrainEngine(tools_definition)
        # Set initial system prompt
        _brain_instance.set_system_prompt(_get_system_prompt_with_datetime())
    else:
        # Update datetime context on each call
        _update_datetime_context(_brain_instance)
    
    return _brain_instance


def _get_system_prompt_with_datetime() -> str:
    """Get system prompt with current datetime injected"""
    from datetime import datetime
    now = datetime.now()
    date_str = now.strftime("%A, %d %B %Y")  # e.g., "Friday, 27 December 2025"
    time_str = now.strftime("%H:%M")  # e.g., "18:06"
    
    datetime_context = f"""
═══════════════════════════════════════════════════════════
                    CURRENT DATE & TIME
═══════════════════════════════════════════════════════════

Current Date: {date_str}
Current Time: {time_str}
Year: {now.year}
Month: {now.month}
Day: {now.day}
Day of Week: {now.strftime("%A")}

IMPORTANT: Use this information when setting reminders!
Example: "3 hari lagi" = {now.day} + 3 = day {now.day + 3}
Example: "minggu depan jumat" = calculate from {date_str}
"""
    return JARVIS_SYSTEM_PROMPT + datetime_context


def _update_datetime_context(brain: BrainEngine):
    """Update the datetime context in existing brain"""
    # For existing sessions, we inject datetime into each request via memory context
    # This is handled in main.py's process_input
    pass


# ============================================================
# Test function
# ============================================================

def test_brain():
    """Simple test untuk Brain Engine"""
    print("=" * 50)
    print("Testing Brain Engine")
    print("=" * 50)
    
    brain = get_brain()
    
    # Test simple query
    result = brain.ask("Halo Jarvis, apa kabar?")
    
    if result["success"]:
        print(f"\n✅ Response: {result['response_text']}")
    else:
        print(f"\n❌ Error: {result['error']}")
    
    # Print stats
    stats = brain.get_stats()
    print(f"\n📊 Stats: {stats}")


if __name__ == "__main__":
    test_brain()
