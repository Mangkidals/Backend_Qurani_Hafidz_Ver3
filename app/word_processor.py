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
        
        # 🎯 TARTEEL-STYLE: Context tracking for better accuracy
        self.previous_words = []  # Last N successfully transcribed words
        self.context_size = 3  # Remember last 3 words for context
        self.look_ahead_count = 2  # Look ahead 2 words if current doesn't match

        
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
        
        🎯 TARTEEL-STYLE: Uses look-ahead matching to avoid jumping
        - If current word doesn't match, check next 2 words
        - This helps when Whisper slightly mishears
        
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
                "is_complete": True,
                "ayah": self.current_ayah,  # 🔧 FIX: Include ayah to prevent KeyError
                "total_words": len(self.reference_words),
                "skipped_words": 0
            }

        
        expected_word = self.reference_words[self.current_word_index]
        
        # Calculate similarity using aligner for current expected word
        result = self.aligner.align_single_word(transcribed_word, expected_word)
        best_similarity = result["similarity"]
        best_match_index = self.current_word_index
        best_result = result
        
        # 🎯 TARTEEL-STYLE LOOK-AHEAD: If current word doesn't match well,
        # check if transcription matches any of the NEXT few expected words
        # This prevents "jumping" when a word is skipped or misheard
        # 
        # 🔧 CONSERVATIVE: Only skip if look-ahead is SIGNIFICANTLY better
        # to avoid false skips when transcription is just noise
        if best_similarity < 0.45:  # Lower threshold to trigger look-ahead
            for ahead in range(1, self.look_ahead_count + 1):
                look_index = self.current_word_index + ahead
                if look_index < len(self.reference_words):
                    look_word = self.reference_words[look_index]
                    look_result = self.aligner.align_single_word(transcribed_word, look_word)
                    
                    # 🔧 FIX: Only use look-ahead if:
                    # 1. Similarity is SIGNIFICANTLY better (>0.15 improvement)
                    # 2. AND look-ahead similarity is at least 0.50 (decent match)
                    improvement = look_result["similarity"] - best_similarity
                    if improvement > 0.15 and look_result["similarity"] >= 0.50:
                        best_similarity = look_result["similarity"]
                        best_match_index = look_index
                        best_result = look_result
                        print(f"[WordProcessor] 🔍 Look-ahead: Better match at index {look_index} ({look_result['similarity']:.2f}, +{improvement:.2f})")

        
        # Use the best match found
        matched_word = self.reference_words[best_match_index]
        
        # Map status
        status_map = {
            "correct": "matched",
            "close": "close",
            "incorrect": "mismatched"
        }
        status = status_map.get(best_result["status"], "mismatched")
        
        response = {
            "word_index": best_match_index,  # Report the actual matched index
            "expected_word": matched_word,
            "transcribed_word": transcribed_word,
            "status": status,  # matched=green, close=green, mismatched=red
            "similarity": best_result["similarity"],
            "is_complete": (best_match_index + 1) >= len(self.reference_words),
            "ayah": self.current_ayah,
            "total_words": len(self.reference_words),
            "skipped_words": best_match_index - self.current_word_index
        }
        
        # 🎯 TARTEEL-STYLE: Track context for matched/close words
        if status in ["matched", "close"]:
            self.previous_words.append(matched_word)
            if len(self.previous_words) > self.context_size:
                self.previous_words = self.previous_words[-self.context_size:]
        
        # 🎯 TARTEEL-STYLE: ALWAYS advance (auto-advance)
        # Color still applies: red for mismatched, green for matched/close
        self.current_word_index = best_match_index + 1
        
        color = "🟢" if status in ["matched", "close"] else "🔴"
        print(f"[WordProcessor] {color} Word {self.current_word_index}/{len(self.reference_words)} - {status}")
        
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
            "progress_percent": (self.current_word_index / len(self.reference_words) * 100) if self.reference_words else 0,
            "context": self.previous_words  # 🎯 Include context for debugging
        }
    
    def reset_ayah(self):
        """Reset untuk ayah baru"""
        self.current_word_index = 0
        self.reference_words = []
        # 🎯 TARTEEL-STYLE: Keep context across ayahs for continuity
        # Only reset if starting a completely new session
    
    def reset_session(self):
        """Reset for new session - clears all context"""
        self.current_word_index = 0
        self.current_ayah = 1
        self.reference_words = []
        self.previous_words = []  # 🎯 Clear context for new session
        self.all_ayah_words = {}
    
    def skip_to_next_ayah(self):
        """Skip ke ayah selanjutnya"""
        self.current_ayah += 1
        self.reset_ayah()
    
    def get_context(self) -> str:
        """Get previous words as context string (for Whisper prompting)"""
        return " ".join(self.previous_words) if self.previous_words else ""

