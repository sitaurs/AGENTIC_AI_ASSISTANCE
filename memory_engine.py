# ============================================================
# JARVIS OS - Memory Engine
# The Soul - Long-term Memory using RAG (ChromaDB)
# ============================================================

"""
Features:
- Persistent storage (survives restart)
- Semantic search (meaning-based, not keyword)
- Auto-trigger on "ingat", "suka", etc.
- Graceful fallback if DB not available
"""

import chromadb
from chromadb.config import Settings
from sentence_transformers import SentenceTransformer
from typing import List, Optional
import logging
import os
from datetime import datetime

from config import (
    CHROMADB_PATH,
    EMBEDDING_MODEL,
    MEMORY_STORE_TRIGGERS,
    DEBUG_MODE
)

# Setup logging
logging.basicConfig(
    level=logging.DEBUG if DEBUG_MODE else logging.INFO,
    format='%(asctime)s - %(name)s - %(levelname)s - %(message)s'
)
logger = logging.getLogger("MemoryEngine")


class MemoryEngine:
    """
    Long-term Memory Engine menggunakan ChromaDB
    
    Menyimpan preferensi dan fakta user selamanya,
    dan melakukan semantic search untuk menemukan
    memori yang relevan dengan query.
    """
    
    def __init__(self):
        """Initialize Memory Engine"""
        self.db_path = CHROMADB_PATH
        self.collection_name = "jarvis_memory"
        
        # Initialize embedder
        logger.info(f"Loading embedding model: {EMBEDDING_MODEL}")
        try:
            self.embedder = SentenceTransformer(EMBEDDING_MODEL)
            logger.info("Embedding model loaded")
        except Exception as e:
            logger.error(f"Failed to load embedding model: {e}")
            self.embedder = None
        
        # Initialize ChromaDB
        self._init_db()
        
        # Track memory triggers
        self.store_triggers = [t.lower() for t in MEMORY_STORE_TRIGGERS]
    
    def _init_db(self):
        """Initialize ChromaDB client and collection"""
        try:
            # Ensure directory exists
            os.makedirs(self.db_path, exist_ok=True)
            
            # Create persistent client
            self.client = chromadb.PersistentClient(
                path=self.db_path,
                settings=Settings(
                    anonymized_telemetry=False,
                    allow_reset=True
                )
            )
            
            # Get or create collection
            self.collection = self.client.get_or_create_collection(
                name=self.collection_name,
                metadata={"description": "JARVIS long-term memory storage"}
            )
            
            logger.info(f"ChromaDB initialized at {self.db_path}")
            logger.info(f"Collection '{self.collection_name}' has {self.collection.count()} memories")
            
        except Exception as e:
            logger.error(f"Failed to initialize ChromaDB: {e}")
            self.client = None
            self.collection = None
    
    def should_store(self, text: str) -> bool:
        """
        Check if text contains trigger words for storing memory
        
        Args:
            text: User input text
            
        Returns:
            True if should store
        """
        text_lower = text.lower()
        return any(trigger in text_lower for trigger in self.store_triggers)
    
    def store(self, text: str, metadata: dict = None) -> bool:
        """
        Store a fact/preference to long-term memory
        
        Args:
            text: Text to store
            metadata: Optional metadata (category, timestamp, etc.)
            
        Returns:
            True if successful
        """
        if not self.collection or not self.embedder:
            logger.warning("Memory storage not available")
            return False
        
        try:
            # Generate embedding
            embedding = self.embedder.encode(text).tolist()
            
            # Generate unique ID
            doc_id = f"mem_{self.collection.count() + 1}_{int(datetime.now().timestamp())}"
            
            # Prepare metadata
            meta = {
                "timestamp": datetime.now().isoformat(),
                "type": "user_memory"
            }
            if metadata:
                meta.update(metadata)
            
            # Add to collection
            self.collection.add(
                documents=[text],
                embeddings=[embedding],
                ids=[doc_id],
                metadatas=[meta]
            )
            
            logger.info(f"💾 Memory stored: {text[:50]}...")
            return True
            
        except Exception as e:
            logger.error(f"Failed to store memory: {e}")
            return False
    
    def retrieve(self, query: str, n_results: int = 3) -> str:
        """
        Retrieve relevant memories based on query
        
        Args:
            query: Search query
            n_results: Number of results to return
            
        Returns:
            Concatenated relevant memories or empty string
        """
        if not self.collection or not self.embedder:
            return ""
        
        if self.collection.count() == 0:
            return ""
        
        try:
            # Generate query embedding
            query_embedding = self.embedder.encode(query).tolist()
            
            # Search
            results = self.collection.query(
                query_embeddings=[query_embedding],
                n_results=min(n_results, self.collection.count())
            )
            
            # Extract documents
            if results['documents'] and results['documents'][0]:
                memories = results['documents'][0]
                combined = " | ".join(memories)
                logger.debug(f"Retrieved {len(memories)} memories for query: {query[:30]}...")
                return combined
            
            return ""
            
        except Exception as e:
            logger.error(f"Failed to retrieve memory: {e}")
            return ""
    
    def search(self, query: str, n_results: int = 5) -> List[dict]:
        """
        Search memories with full details
        
        Args:
            query: Search query
            n_results: Number of results
            
        Returns:
            List of memory dicts with id, text, metadata, distance
        """
        if not self.collection or not self.embedder:
            return []
        
        if self.collection.count() == 0:
            return []
        
        try:
            query_embedding = self.embedder.encode(query).tolist()
            
            results = self.collection.query(
                query_embeddings=[query_embedding],
                n_results=min(n_results, self.collection.count()),
                include=["documents", "metadatas", "distances"]
            )
            
            memories = []
            for i in range(len(results['ids'][0])):
                memories.append({
                    "id": results['ids'][0][i],
                    "text": results['documents'][0][i],
                    "metadata": results['metadatas'][0][i] if results['metadatas'] else {},
                    "distance": results['distances'][0][i] if results['distances'] else None
                })
            
            return memories
            
        except Exception as e:
            logger.error(f"Failed to search memories: {e}")
            return []
    
    def delete(self, memory_id: str) -> bool:
        """
        Delete a specific memory
        
        Args:
            memory_id: ID of memory to delete
            
        Returns:
            True if successful
        """
        if not self.collection:
            return False
        
        try:
            self.collection.delete(ids=[memory_id])
            logger.info(f"Memory deleted: {memory_id}")
            return True
        except Exception as e:
            logger.error(f"Failed to delete memory: {e}")
            return False
    
    def clear_all(self) -> bool:
        """
        Clear all memories (use with caution!)
        
        Returns:
            True if successful
        """
        if not self.client:
            return False
        
        try:
            self.client.delete_collection(self.collection_name)
            self._init_db()
            logger.warning("All memories cleared!")
            return True
        except Exception as e:
            logger.error(f"Failed to clear memories: {e}")
            return False
    
    def get_count(self) -> int:
        """Get total number of stored memories"""
        if not self.collection:
            return 0
        return self.collection.count()
    
    def get_all(self, limit: int = 100) -> List[dict]:
        """
        Get all memories (for debugging/admin)
        
        Args:
            limit: Maximum number to return
            
        Returns:
            List of all memories
        """
        if not self.collection:
            return []
        
        try:
            results = self.collection.get(
                limit=limit,
                include=["documents", "metadatas"]
            )
            
            memories = []
            for i in range(len(results['ids'])):
                memories.append({
                    "id": results['ids'][i],
                    "text": results['documents'][i],
                    "metadata": results['metadatas'][i] if results['metadatas'] else {}
                })
            
            return memories
            
        except Exception as e:
            logger.error(f"Failed to get all memories: {e}")
            return []


# ============================================================
# Singleton instance
# ============================================================

_memory_instance: Optional[MemoryEngine] = None

def get_memory() -> MemoryEngine:
    """Get or create singleton MemoryEngine instance"""
    global _memory_instance
    
    if _memory_instance is None:
        _memory_instance = MemoryEngine()
    
    return _memory_instance


# ============================================================
# Convenience functions
# ============================================================

def store_memory(text: str, metadata: dict = None) -> bool:
    """Store a memory (convenience function)"""
    return get_memory().store(text, metadata)


def retrieve_memory(query: str, n_results: int = 3) -> str:
    """Retrieve relevant memories (convenience function)"""
    return get_memory().retrieve(query, n_results)


def check_and_store(text: str) -> bool:
    """
    Check if text should be stored and store it
    
    Returns:
        True if stored, False otherwise
    """
    memory = get_memory()
    if memory.should_store(text):
        return memory.store(text)
    return False


# ============================================================
# Test function
# ============================================================

def test_memory():
    """Test Memory Engine"""
    print("=" * 50)
    print("Testing Memory Engine")
    print("=" * 50)
    
    memory = get_memory()
    
    # Test store
    print("\n📝 Storing memories...")
    memory.store("Boss suka kopi hitam tanpa gula")
    memory.store("Boss pakai Python 3.10 untuk development")
    memory.store("Boss suka musik Jazz untuk kerja")
    
    print(f"Total memories: {memory.get_count()}")
    
    # Test retrieve
    print("\n🔍 Retrieving memories...")
    result = memory.retrieve("minuman favorit")
    print(f"Query 'minuman favorit': {result}")
    
    result = memory.retrieve("bahasa pemrograman")
    print(f"Query 'bahasa pemrograman': {result}")
    
    # Test search with details
    print("\n🔎 Searching with details...")
    results = memory.search("kesukaan boss", n_results=3)
    for r in results:
        print(f"  - {r['text'][:50]}... (distance: {r['distance']:.3f})")
    
    print("\n✅ Memory Engine test complete!")


if __name__ == "__main__":
    test_memory()
