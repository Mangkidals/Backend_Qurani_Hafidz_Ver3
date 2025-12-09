"""
Word-by-word transcript processing module
Memproses transcript per kata dan mengirim feedback real-time

OPTIMIZED: Terima words langsung dari Flutter (tidak fetch dari database)
"""

from typing import List, Dict, Optional
from .text_alignment import TextAligner

class WordProcessor:
    def __init__(self, text_aligner: TextAligner):
        self.aligner = text_aligner
        self.current_word_index = 0
        self.current_ayah = 1
        self.reference_words = []  # List of words in current ayah
        self.all_ayah_words = {}  # Cache: {ayah_number: [words]} dari Flutter
        
    def set_ayah_words_from_flutter(self, ayah_words_map: Dict[int, List[str]]):
        """
        Set words langsung dari Flutter (tidak perlu fetch dari database)
        
        Args:
            ayah_words_map: {1: ["بِسْمِ", "اللَّهِ", ...], 2: [...], ...}
        """
        self.all_ayah_words = ayah_words_map
        print(f"[WordProcessor] Received {len(ayah_words_map)} ayahs from Flutter")
        
    async def load_ayah_words(self, surah_number: int, ayah_number: int):
        """
        Load reference words for specific ayah
        OPTIMIZED: Use cached words from Flutter first
        """
        # ✅ FAST PATH: Use words from Flutter cache
        if ayah_number in self.all_ayah_words:
            self.reference_words = self.all_ayah_words[ayah_number]
            self.current_ayah = ayah_number
            self.current_word_index = 0
            print(f"[WordProcessor] Loaded {len(self.reference_words)} words for ayah {ayah_number} (from Flutter)")
            return self.reference_words
        
        # ⚠️ FALLBACK: Load from text_aligner (legacy - will be slow)
        print(f"[WordProcessor] WARNING: Ayah {ayah_number} not in Flutter cache, using fallback...")
        verses = await self.aligner.get_surah_verses(surah_number)
        
        if verses and ayah_number <= len(verses):
            ayah_data = verses[ayah_number - 1]
            self.reference_words = ayah_data.get("words", [])
            self.current_ayah = ayah_number
            self.current_word_index = 0
            
            print(f"[WordProcessor] Loaded {len(self.reference_words)} words for ayah {ayah_number} (FALLBACK)")
            return self.reference_words
        
        return []
    
    def process_word(self, transcribed_word: str) -> Dict:
        """
        Process single transcribed word and match with current expected word
        
        Returns:
            {
                "word_index": 0,
                "expected_word": "بِسْمِ",
                "transcribed_word": "بسم",
                "status": "matched" | "mismatched" | "pending",
                "similarity": 0.95,
                "is_complete": False  # True jika ayah sudah selesai
            }
        """
        if self.current_word_index >= len(self.reference_words):
            return {
                "word_index": self.current_word_index,
                "expected_word": "",
                "transcribed_word": transcribed_word,
                "status": "overflow",  # Sudah melewati jumlah kata dalam ayah
                "similarity": 0.0,
                "is_complete": True
            }
        
        expected_word = self.reference_words[self.current_word_index]
        
        # Calculate similarity using aligner
        result = self.aligner.align_single_word(transcribed_word, expected_word)
        
        # Map status
        status_map = {
            "correct": "matched",
            "close": "close",
            "incorrect": "mismatched"
        }
        status = status_map.get(result["status"], "mismatched")
        
        response = {
            "word_index": self.current_word_index,
            "expected_word": expected_word,
            "transcribed_word": transcribed_word,
            "status": status,
            "similarity": result["similarity"],
            "is_complete": (self.current_word_index + 1) >= len(self.reference_words),
            "ayah": self.current_ayah,
            "total_words": len(self.reference_words)
        }
        
        # Advance jika matched atau close
        if status in ["matched", "close"]:
            self.current_word_index += 1
            print(f"[WordProcessor] Word {self.current_word_index}/{len(self.reference_words)} - {status}")
        
        return response
    
    def process_transcript_words(self, transcript: str) -> List[Dict]:
        """
        Process transcript yang bisa terdiri dari beberapa kata
        Returns list of word feedback
        """
        # Normalize and split transcript
        normalized = self.aligner.normalize_arabic(transcript, mode="strict")
        words = normalized.split()
        
        results = []
        for word in words:
            result = self.process_word(word)
            results.append(result)
            
            # Stop jika ayah sudah complete
            if result["is_complete"]:
                break
        
        return results
    
    def get_current_progress(self) -> Dict:
        """Get current word progress"""
        return {
            "ayah": self.current_ayah,
            "word_index": self.current_word_index,
            "total_words": len(self.reference_words),
            "progress_percent": (self.current_word_index / len(self.reference_words) * 100) if self.reference_words else 0
        }
    
    def reset_ayah(self):
        """Reset untuk ayah baru"""
        self.current_word_index = 0
        self.reference_words = []
    
    def skip_to_next_ayah(self):
        """Skip ke ayah selanjutnya"""
        self.current_ayah += 1
        self.reset_ayah()
