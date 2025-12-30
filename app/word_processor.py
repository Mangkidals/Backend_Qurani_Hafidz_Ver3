"""
Word-by-word transcript processing module
Memproses transcript per kata dan mengirim feedback real-time

OPTIMIZED: Terima words langsung dari Flutter (tidak fetch dari database)
"""

from typing import List, Dict, Optional
from .text_alignment import TextAligner

class WordProcessor:
    # Arabic numeral characters (٠١٢٣٤٥٦٧٨٩) - ayah markers to skip
    ARABIC_NUMERALS = set('٠١٢٣٤٥٦٧٨٩۰۱۲۳۴۵۶۷۸۹0123456789')
    
    @staticmethod
    def is_ayah_marker(word: str) -> bool:
        """Check if word is an ayah number marker (should be skipped)"""
        if not word:
            return False
        # Remove spaces and check if all characters are Arabic/Persian numerals
        cleaned = word.strip()
        return all(c in WordProcessor.ARABIC_NUMERALS for c in cleaned)
    
    def __init__(self, text_aligner: TextAligner):
        self.aligner = text_aligner
        self.current_word_index = 0
        self.current_ayah = 1
        self.reference_words = []  # List of words in current ayah
        self.all_ayah_words = {}  # Cache: {ayah_number: [words]} dari Flutter
        self.fail_streak = 0  # Count consecutive non-advances
        
        # 🎯 TARTEEL-STYLE: Context tracking for better accuracy
        self.previous_words = []  # Last N successfully transcribed words
        self.context_size = 3  # Remember last 3 words for context
        self.look_ahead_count = 0  # 🎯 TARTEEL-STYLE: Look ahead 3 words if current doesn't match
    
    def get_previous_context(self) -> str:
        """
        Get previous matched words as context string for Whisper prompt.
        Returns last 2-3 matched words joined by space.
        """
        if not self.previous_words:
            return None
        # Return last 2-3 words as context
        return " ".join(self.previous_words[-3:])
    
    def get_upcoming_words(self, count: int = 3) -> list:
        """
        🎯 GUIDED TRANSCRIPTION: Get upcoming expected words for Whisper prompt.
        
        This helps Whisper know what vocabulary to expect, improving accuracy.
        
        Args:
            count: Number of upcoming words to return (default 3)
        
        Returns:
            List of upcoming expected words
        """
        upcoming = []
        
        # Get words from current position in current ayah
        if self.reference_words:
            for i in range(self.current_word_index, min(self.current_word_index + count, len(self.reference_words))):
                word = self.reference_words[i]
                if not self.is_ayah_marker(word):
                    upcoming.append(word)
        
        # If we need more words and have more ayahs cached, get from next ayah
        if len(upcoming) < count and self.all_ayah_words:
            next_ayah = self.current_ayah + 1
            if next_ayah in self.all_ayah_words:
                next_words = self.all_ayah_words[next_ayah]
                for word in next_words:
                    if len(upcoming) >= count:
                        break
                    if not self.is_ayah_marker(word):
                        upcoming.append(word)
        
        return upcoming

        
    def set_ayah_words_from_flutter(self, ayah_words_map: Dict[int, List[str]]):
        """
        Set words langsung dari Flutter (tidak perlu fetch dari database)
        
        🔧 FIX: Filters out ayah number markers (١, ٢, ٣, etc.)
        
        Args:
            ayah_words_map: {1: ["بِسْمِ", "اللَّهِ", ...], 2: [...], ...}
        """
        # Filter out ayah markers from each ayah's words
        filtered_map = {}
        total_filtered = 0
        for ayah_num, words in ayah_words_map.items():
            filtered_words = [w for w in words if not self.is_ayah_marker(w)]
            filtered_map[ayah_num] = filtered_words
            total_filtered += len(words) - len(filtered_words)
        
        self.all_ayah_words = filtered_map
        
        if total_filtered > 0:
            print(f"[WordProcessor] Received {len(ayah_words_map)} ayahs from Flutter (filtered {total_filtered} ayah markers)")
        else:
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
            self.fail_streak = 0
            print(f"[WordProcessor] Loaded {len(self.reference_words)} words for ayah {ayah_number} (from Flutter)")
            return self.reference_words
        
        # ⚠️ FALLBACK: Load from text_aligner with timeout protection
        print(f"[WordProcessor] WARNING: Ayah {ayah_number} not in Flutter cache, using fallback...")
        
        import asyncio
        try:
            # 🔧 FIX: Add timeout to prevent blocking too long
            verses = await asyncio.wait_for(
                self.aligner.get_surah_verses(surah_number),
                timeout=3.0  # Max 3 seconds
            )
        except asyncio.TimeoutError:
            print(f"[WordProcessor] TIMEOUT loading ayah {ayah_number} from database")
            self.reference_words = []
            self.current_ayah = ayah_number
            self.current_word_index = 0
            return []
        
        if verses and ayah_number <= len(verses):
            ayah_data = verses[ayah_number - 1]
            self.reference_words = ayah_data.get("words", [])
            self.current_ayah = ayah_number
            self.current_word_index = 0
            self.fail_streak = 0
            
            print(f"[WordProcessor] Loaded {len(self.reference_words)} words for ayah {ayah_number} (FALLBACK)")
            return self.reference_words
        
        return []
    
    def process_word(self, transcribed_word: str) -> Dict:
        """
        Process single transcribed word and match with current expected word
        
        TARTEEL-STYLE: Uses look-ahead matching to avoid jumping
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
                "status": "overflow",
                "similarity": 0.0,
                "is_complete": True,
                "ayah": self.current_ayah,
                "total_words": len(self.reference_words),
                "skipped_words": 0
            }
        
        expected_word = self.reference_words[self.current_word_index]
        
        # 🔧 FIX: Auto-skip ayah number markers (١, ٢, ٣, etc.)
        # These are page decorations, not words to recite
        while self.is_ayah_marker(expected_word):
            print(f"[WP] ⏭️ Skipping ayah marker: '{expected_word}' at idx={self.current_word_index}")
            self.current_word_index += 1
            
            # Check if we've reached end of ayah
            if self.current_word_index >= len(self.reference_words):
                return {
                    "word_index": self.current_word_index - 1,
                    "expected_word": expected_word,
                    "transcribed_word": transcribed_word,
                    "status": "matched",  # Auto-match ayah marker
                    "similarity": 1.0,
                    "is_complete": True,
                    "ayah": self.current_ayah,
                    "total_words": len(self.reference_words),
                    "skipped_words": 0
                }
            
            expected_word = self.reference_words[self.current_word_index]
        
        # 🔧 DEBUG: Log comparison
        print(f"[WP DEBUG] Comparing: trans='{transcribed_word}' vs exp='{expected_word}' (idx={self.current_word_index})")
        
        # Calculate similarity using aligner for current expected word
        result = self.aligner.align_single_word(transcribed_word, expected_word)
        best_similarity = result["similarity"]
        best_match_index = self.current_word_index
        best_result = result
        
        # Just use direct word matching - no look-ahead skipping        
        # Use the best match found
        matched_word = self.reference_words[best_match_index]
        
        # Map status
        status_map = {
            "correct": "matched",
            "close": "close",
            "incorrect": "mismatched"
        }
        status = status_map.get(best_result["status"], "mismatched")
        
        # 🎯 TARTEEL-STYLE: ALWAYS advance to next word
        # Status determines COLOR (green/red), not whether we advance
        # User reads → we listen → we mark correct or wrong → we move to next word
        is_last_word = (best_match_index + 1) >= len(self.reference_words)
        
        # ALWAYS advance - Tarteel never gets stuck
        can_advance = True
        
        skipped_words = best_match_index - self.current_word_index
        
        response = {
            "word_index": best_match_index,
            "expected_word": matched_word,
            "transcribed_word": transcribed_word,
            "status": status,  # matched=green, close=green, mismatched=red
            "similarity": best_result["similarity"],
            "is_complete": is_last_word,
            "ayah": self.current_ayah,
            "total_words": len(self.reference_words),
            "skipped_words": skipped_words
        }
        
        # 🎯 TARTEEL-STYLE: Track context for matched/close words
        if status in ["matched", "close"]:
            self.previous_words.append(matched_word)
            if len(self.previous_words) > self.context_size:
                self.previous_words = self.previous_words[-self.context_size:]
        
        # ALWAYS advance - natural like Tarteel
        self.current_word_index = best_match_index + 1
        
        color = "🟢" if status in ["matched", "close"] else "🔴"
        print(f"[WordProcessor] {color} Word {self.current_word_index}/{len(self.reference_words)} - {status} ({best_result['similarity']:.2f})")
        
        return response
    
    def process_transcript_words(self, transcript: str) -> List[Dict]:
        """
        Process transcript yang bisa terdiri dari beberapa kata
        
        🎯 BEST-MATCH LOGIC: For each expected word, find the BEST matching
        transcribed word across ALL transcribed words (not sequential).
        
        This handles cases like:
        - User says: "الحكيم"
        - Whisper hears: "ومن يكان الهقيم"
        - Best match: "الهقيم" matches "الحكيم" (not "ومن")
        
        Returns list of word feedback
        """
        # Normalize and split transcript
        normalized = self.aligner.normalize_arabic(transcript, mode="strict")
        trans_words = normalized.split()
        
        if not trans_words:
            return []
        
        results = []
        
        # Get current expected word
        if self.current_word_index >= len(self.reference_words):
            return results
        
        expected_word = self.reference_words[self.current_word_index]
        
        # Skip ayah markers
        while self.is_ayah_marker(expected_word):
            self.current_word_index += 1
            if self.current_word_index >= len(self.reference_words):
                return results
            expected_word = self.reference_words[self.current_word_index]
        
        # 🎯 BEST-MATCH: Find transcribed word with highest similarity to expected
        best_similarity = 0.0
        best_trans_word = trans_words[0]
        
        for tw in trans_words:
            result = self.aligner.align_single_word(tw, expected_word)
            sim = result["similarity"]
            if sim > best_similarity:
                best_similarity = sim
                best_trans_word = tw
        
        print(f"[WP DEBUG] Comparing: trans='{best_trans_word}' vs exp='{expected_word}' (idx={self.current_word_index})")
        
        # Process the best matching word
        result = self.process_word(best_trans_word)
        results.append(result)
        
        # If we matched well, also try to process additional words that might be in transcript
        if best_similarity >= 0.35 and len(trans_words) > 1:
            # Process remaining expected words if we have more transcribed words
            remaining_trans = [w for w in trans_words if w != best_trans_word]
            for tw in remaining_trans[:2]:  # Process up to 2 more words
                if self.current_word_index >= len(self.reference_words):
                    break
                if result.get("is_complete"):
                    break
                result = self.process_word(tw)
                results.append(result)
        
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

