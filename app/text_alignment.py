import re
import os
import httpx
from typing import List, Dict, Optional
from difflib import SequenceMatcher
import unicodedata
from dotenv import load_dotenv
from pathlib import Path

# Load environment variables from .env file
_ENV_FILE = Path(__file__).parent.parent / ".env"
if _ENV_FILE.exists():
    load_dotenv(_ENV_FILE)

# 🎯 PHONETIC ARABIC SIMILARITY MAP
# Letters that sound similar and are often confused by ASR
ARABIC_PHONETIC_GROUPS = {
    # Hamza variations - all variations of glottal stop
    'hamza': ['ء', 'أ', 'إ', 'آ', 'ئ', 'ؤ'],
    
    # Ta variations - ta marbuta often sounds like ha
    'ta_marbuta': ['ة', 'ه', 'ت'],
    
    # Alif variations - alif sounds
    'alif': ['ا', 'ى', 'آ', 'أ', 'إ'],
    
    # Emphatic vs non-emphatic pairs
    'emphatic_t': ['ط', 'ت'],  # Ta vs empathetic Ta
    'emphatic_s': ['ص', 'س'],  # Sin vs empathetic Sad
    'emphatic_d': ['ض', 'د'],  # Dal vs empathetic Dhad
    'emphatic_z': ['ظ', 'ز', 'ذ'],  # Zay vs Dha vs Thal
    
    # Throat letters - commonly confused
    'throat': ['ع', 'ء', 'ح', 'ه'],
    
    # Similar sounding fricatives
    'sibilants': ['س', 'ث', 'ص'],
    'fricatives': ['ش', 'ج'],
    
    # Waw and Ya variations
    'waw_ya': ['و', 'ؤ'],
    'ya_variations': ['ي', 'ى', 'ئ'],
    
    # 🔧 NEW: Commonly confused pairs (was MISSING!)
    'velar_stops': ['ق', 'ك'],      # Qaf/Kaf - very commonly confused
    'liquids': ['ر', 'ل'],          # Ra/Lam - commonly confused by ASR
    'pharyngeals': ['خ', 'ح', 'ه'], # Throat fricatives
    'uvulars': ['غ', 'خ'],          # Back of throat
    'labials': ['ب', 'م'],          # Lip sounds
    'dentals': ['ت', 'ث', 'ط'],     # Dental sounds
    'nasals': ['ن', 'م'],           # Nasal sounds
}

# Build reverse lookup: letter -> group name
ARABIC_PHONETIC_LOOKUP = {}
for group_name, letters in ARABIC_PHONETIC_GROUPS.items():
    for letter in letters:
        if letter not in ARABIC_PHONETIC_LOOKUP:
            ARABIC_PHONETIC_LOOKUP[letter] = []
        ARABIC_PHONETIC_LOOKUP[letter].append(group_name)


def phonetic_char_similarity(char1: str, char2: str) -> float:
    """
    Calculate phonetic similarity between two Arabic characters.
    Returns 1.0 for identical, 0.7-0.9 for phonetically similar, 0.0 for different.
    """
    if char1 == char2:
        return 1.0
    
    # Check if they belong to the same phonetic group
    groups1 = set(ARABIC_PHONETIC_LOOKUP.get(char1, []))
    groups2 = set(ARABIC_PHONETIC_LOOKUP.get(char2, []))
    
    common_groups = groups1 & groups2
    
    if common_groups:
        # Characters are phonetically similar
        # Score based on group type
        if 'hamza' in common_groups or 'alif' in common_groups:
            return 0.95  # Hamza/Alif variations are very similar
        if 'ta_marbuta' in common_groups:
            return 0.90  # Ta marbuta often sounds like ha
        if any(g.startswith('emphatic') for g in common_groups):
            return 0.80  # Emphatic pairs are somewhat similar
        if 'throat' in common_groups:
            return 0.75  # Throat letters can be confused
        if 'ya_variations' in common_groups or 'waw_ya' in common_groups:
            return 0.85  # Ya/Waw variations
        return 0.70  # Other phonetic similarities
    
    return 0.0  # No phonetic similarity


def calculate_phonetic_similarity(str1: str, str2: str) -> float:
    """
    Calculate similarity between two Arabic strings using phonetic matching.
    This is more tolerant than SequenceMatcher for ASR output.
    """
    if not str1 or not str2:
        return 0.0
    
    if str1 == str2:
        return 1.0
    
    # Use dynamic programming for phonetic alignment
    len1, len2 = len(str1), len(str2)
    
    # Edge case: very different lengths suggest low similarity
    length_ratio = min(len1, len2) / max(len1, len2)
    if length_ratio < 0.5:
        # Fall back to standard SequenceMatcher for very different lengths
        return SequenceMatcher(None, str1, str2).ratio()
    
    # Compute phonetic similarity using character-by-character comparison
    matches = 0
    partial_matches = 0
    
    # Simple approach: compare character by character for similar length strings
    min_len = min(len1, len2)
    for i in range(min_len):
        char_sim = phonetic_char_similarity(str1[i], str2[i])
        if char_sim == 1.0:
            matches += 1
        elif char_sim > 0:
            partial_matches += char_sim
    
    # Calculate weighted similarity
    total_positions = max(len1, len2)
    similarity = (matches + partial_matches) / total_positions
    
    # Boost score if standard SequenceMatcher also gives high score
    seq_similarity = SequenceMatcher(None, str1, str2).ratio()
    
    # Return the higher of phonetic or sequence matching
    return max(similarity, seq_similarity)


class TextAligner:
    def __init__(self):
        """Initialize text aligner for Arabic Quran text"""
        self.supabase_url = os.getenv("SUPABASE_URL", "")
        self.service_key = os.getenv("SUPABASE_SERVICE_KEY", "")
        
        self.headers = {
            "apikey": self.service_key,
            "Authorization": f"Bearer {self.service_key}",
            "Content-Type": "application/json"
        }
        
        self.cache = {}  # Cache for surah data
        
        # 🎯 Enable phonetic matching for Quran
        self.use_phonetic_matching = True

    
    async def _load_surah_from_supabase(self, surah_number: int) -> List[Dict]:
        """Load surah data from Supabase words table (per word, grouped by ayah)"""
        if surah_number in self.cache:
            return self.cache[surah_number]
        
        if not self.supabase_url or not self.service_key:
            print("Warning: Supabase not configured")
            return []
        
        try:
            async with httpx.AsyncClient() as client:
                # Try different possible column names for word position
                possible_columns = ['location', 'position', 'word_number', 'id']
                response = None
                
                for position_col in possible_columns:
                    try:
                        response = await client.get(
                            f"{self.supabase_url}/rest/v1/words?surah=eq.{surah_number}&select=*&order=ayah.asc,{position_col}.asc&limit=10000",
                            headers=self.headers
                        )
                        
                        if response.status_code == 200:
                            print(f"✅ Backend: Success with column '{position_col}'")
                            break
                        else:
                            print(f"❌ Backend: Failed with '{position_col}': {response.status_code}")
                    except Exception as e:
                        print(f"❌ Backend: Error with '{position_col}': {e}")
                        continue
                
                if response and response.status_code == 200:
                    data = response.json()
                    
                    # Debug: print structure of first word
                    if data:
                        print(f"📋 First word keys: {list(data[0].keys())}")
                    
                    # Group words by ayah number
                    ayah_words_map = {}
                    for word in data:
                        ayah_num = word['ayah']
                        word_text = (word.get('text_uthmani') or 
                                   word.get('text_simple') or 
                                   word.get('text') or
                                   word.get('arabic') or
                                   word.get('word') or '')
                        
                        if ayah_num not in ayah_words_map:
                            ayah_words_map[ayah_num] = []
                        ayah_words_map[ayah_num].append(word_text)
                    
                    # Convert to verses list
                    verses = []
                    for ayah_num in sorted(ayah_words_map.keys()):
                        words = ayah_words_map[ayah_num]
                        full_text = ' '.join(words)
                        
                        verses.append({
                            "number": ayah_num,
                            "text": full_text,
                            "words": words,
                            "no_tashkeel": self.normalize_arabic(full_text, mode="strict")
                        })
                    
                    print(f"✅ Backend loaded {len(verses)} verses for Surah {surah_number}")
                    
                    # Handle Bismillah
                    if surah_number not in [1, 9] and verses:
                        if 'بِسۡمِ ٱللَّهِ' in verses[0]['text']:
                            print(f"Backend: Removing Bismillah from Surah {surah_number}")
                            verses = verses[1:]
                            for v in verses:
                                v['number'] = v['number'] - 1
                    
                    self.cache[surah_number] = verses
                    return verses
                else:
                    print(f"Backend: All attempts failed, trying fallback...")
                    return await self._load_surah_from_m10(surah_number)
        
        except Exception as e:
            print(f"Backend: Error loading from words table: {e}")
            return await self._load_surah_from_m10(surah_number)
    
    async def _load_surah_from_m10(self, surah_number: int) -> List[Dict]:
        """Fallback: Load from m10_quran_ayah table"""
        try:
            async with httpx.AsyncClient() as client:
                response = await client.get(
                    f"{self.supabase_url}/rest/v1/m10_quran_ayah?surah_id=eq.{surah_number}&select=*&order=ayah.asc",
                    headers=self.headers
                )
                
                if response.status_code == 200:
                    data = response.json()
                    verses = []
                    
                    for ayah in data:
                        words = []
                        if ayah.get('words_array') and isinstance(ayah['words_array'], list):
                            words = ayah['words_array']
                        else:
                            words = ayah['arabic'].split(' ')
                        
                        verses.append({
                            "number": ayah['ayah'],
                            "text": ayah['arabic'],
                            "words": words,
                            "no_tashkeel": self.normalize_arabic(ayah['arabic'], mode="strict")
                        })
                    
                    if surah_number not in [1, 9] and verses:
                        if 'بِسۡمِ ٱللَّهِ' in verses[0]['text']:
                            verses = verses[1:]
                            for v in verses:
                                v['number'] = v['number'] - 1
                    
                    return verses
                else:
                    print(f"Backend fallback failed: {response.status_code}")
                    return []
        except Exception as e:
            print(f"Backend fallback error: {e}")
            return []
    
    def normalize_arabic(self, text: str, mode: str = "strict") -> str:
        """
        Normalize Arabic text by removing diacritics
        
        Args:
            text: Arabic text to normalize
            mode: "strict" (default) or "loose"
        """
        # Remove Arabic diacritics (tashkeel)
        arabic_diacritics = re.compile("""
            ّ    | # Tashdid
            َ    | # Fatha
            ً    | # Tanwin Fath
            ُ    | # Damma
            ٌ    | # Tanwin Damm
            ِ    | # Kasra
            ٍ    | # Tanwin Kasr
            ْ    | # Sukun
            ـ     # Tatwil/Kashida
        """, re.VERBOSE)
        
        text = arabic_diacritics.sub('', text)
        
        # Remove extra marks and punctuation
        text = re.sub(r"[\u0610-\u061A\u064B-\u065F\u06D6-\u06ED]", "", text)
        text = re.sub(r"[\.,;:!\?\-\(\)\[\]\{\}\"',؛…ـ]", " ", text)
        text = re.sub(r"[0-9]", " ", text)
        
        # STRICT MODE: Keep letter variations
        if mode == "strict":
            text = ' '.join(text.split())
            return text.strip()
        
        # LOOSE MODE: Normalize letter variations
        if mode == "loose":
            text = text.replace('أ', 'ا')
            text = text.replace('إ', 'ا')
            text = text.replace('آ', 'ا')
            text = text.replace('ة', 'ه')
            text = text.replace('ى', 'ي')
        
        text = ' '.join(text.split())
        return text.strip()
    
    def calculate_similarity(self, str1: str, str2: str, use_loose: bool = False, use_phonetic: bool = None) -> float:
        """Calculate similarity ratio between two strings
        
        Args:
            str1: First string to compare
            str2: Second string to compare
            use_loose: If True, normalize letter variations
            use_phonetic: If True/None with phonetic enabled, use phonetic matching
        
        Returns:
            Similarity score between 0.0 and 1.0
        """
        mode = "loose" if use_loose else "strict"
        str1_normalized = self.normalize_arabic(str1, mode=mode)
        str2_normalized = self.normalize_arabic(str2, mode=mode)
        
        # 🎯 Use phonetic matching for better Arabic ASR accuracy
        should_use_phonetic = use_phonetic if use_phonetic is not None else self.use_phonetic_matching
        
        if should_use_phonetic:
            return calculate_phonetic_similarity(str1_normalized, str2_normalized)
        else:
            return SequenceMatcher(None, str1_normalized, str2_normalized).ratio()
    
    async def get_surah_verses(self, surah_number: int) -> List[Dict]:
        """Get verses for a specific surah"""
        return await self._load_surah_from_supabase(surah_number)
    
    def align_words(self, transcribed_text: str, reference_text: str) -> Dict:
        """Align transcribed words with reference text"""
        transcribed_norm = self.normalize_arabic(transcribed_text, mode="strict")
        reference_norm = self.normalize_arabic(reference_text, mode="strict")
        
        transcribed_words = transcribed_norm.split()
        reference_words = reference_norm.split()
        
        result_words = []
        
        for i, ref_word in enumerate(reference_words):
            if i < len(transcribed_words):
                trans_word = transcribed_words[i]
                similarity = self.calculate_similarity(trans_word, ref_word)
                
                if similarity >= 0.30:
                    status = "matched"
                elif similarity >= 0.10:
                    status = "mismatched"
                else:
                    status = "skipped"
            else:
                status = "skipped"
            
            result_words.append({
                "text": ref_word,
                "status": status
            })
        
        return {
            "words": result_words,
            "transcribed": transcribed_text,
            "reference": reference_text
        }
    
    def calculate_accuracy(self, alignment_results: List[Dict]) -> Dict[str, float]:
        """Calculate overall accuracy metrics"""
        total_words = len(alignment_results)
        if total_words == 0:
            return {"matched": 0.0, "errors": 0.0, "skipped": 0.0}
        
        matched = sum(1 for w in alignment_results if w["status"] == "matched")
        mismatched = sum(1 for w in alignment_results if w["status"] == "mismatched")
        skipped = sum(1 for w in alignment_results if w["status"] == "skipped")
        
        return {
            "matched": (matched / total_words) * 100,
            "errors": (mismatched / total_words) * 100,
            "skipped": (skipped / total_words) * 100
        }
    
    def align_single_word(self, transcribed_word: str, expected_word: str) -> Dict:
        """
        Compare single word with expected word (for per-word verification)
        
        🔧 FIX: Handle multi-word transcriptions (e.g., "بِسْمِ اللَّهِ")
        by extracting the first word for comparison
        
        Args:
            transcribed_word: Word from speech recognition (may contain spaces)
            expected_word: Expected word from Quran
        
        Returns:
            {
                "word": expected_word,
                "transcribed": transcribed_word,
                "similarity": 0.85,
                "status": "correct",  # "correct", "incorrect", "close"
                "normalized_match": True
            }
        """
        # 🔧 EDGE CASE: Handle None or empty inputs
        if not transcribed_word or not expected_word:
            return {
                "word": expected_word or "",
                "transcribed": transcribed_word or "",
                "similarity": 0.0,
                "status": "incorrect",
                "normalized_match": False
            }
        
        # 🔧 FIX: Handle multi-word transcriptions (Whisper sometimes outputs 2+ words)
        # Strategy: Try to find expected word in any part of transcription
        trans_norm_full = self.normalize_arabic(transcribed_word, mode="strict")
        exp_norm = self.normalize_arabic(expected_word, mode="strict")
        
        # 🔧 DEBUG: Log what we're comparing
        # print(f"[ALIGN] Trans: '{transcribed_word}' -> '{trans_norm_full}' | Exp: '{expected_word}' -> '{exp_norm}'")
        
        # 🔧 EDGE CASE: Handle empty normalized strings
        if not trans_norm_full or not exp_norm:
            return {
                "word": expected_word,
                "transcribed": transcribed_word,
                "similarity": 0.0,
                "status": "incorrect",
                "normalized_match": False
            }
        
        # Split transcribed text into words
        trans_words = trans_norm_full.split()
        
        # 🔧 EDGE CASE: Empty after split
        if not trans_words:
            return {
                "word": expected_word,
                "transcribed": transcribed_word,
                "similarity": 0.0,
                "status": "incorrect",
                "normalized_match": False
            }
        
        # If transcription has multiple words, try each one
        if len(trans_words) > 1:
            best_similarity = 0.0
            best_trans = trans_words[0]
            
            for trans_word in trans_words:
                # Exact match check
                if trans_word == exp_norm:
                    return {
                        "word": expected_word,
                        "transcribed": transcribed_word,
                        "similarity": 1.0,
                        "status": "correct",
                        "normalized_match": True
                    }
                
                # Similarity check - use phonetic matching
                sim = calculate_phonetic_similarity(trans_word, exp_norm)
                if sim > best_similarity:
                    best_similarity = sim
                    best_trans = trans_word
            
            # Use best match from multi-word transcription
            trans_norm = best_trans
            similarity = best_similarity
        else:
            trans_norm = trans_norm_full
            similarity = None  # Will calculate below
        
        # ⚡ FAST PATH: Exact match
        if trans_norm == exp_norm:
            return {
                "word": expected_word,
                "transcribed": transcribed_word,
                "similarity": 1.0,
                "status": "correct",
                "normalized_match": True
            }
        
        # 🔧 Fast check: substring match = likely correct
        if len(trans_norm) >= 2 and len(exp_norm) >= 2:
            if trans_norm in exp_norm or exp_norm in trans_norm:
                return {
                    "word": expected_word,
                    "transcribed": transcribed_word,
                    "similarity": 0.7,
                    "status": "correct",
                    "normalized_match": False
                }
        
        # Calculate similarity if not already computed - use phonetic matching
        if similarity is None:
            similarity = calculate_phonetic_similarity(trans_norm, exp_norm)
        
        # Determine status based on threshold
        # 🔧 BALANCED: Not too strict, not too loose
        # Prevents noise from matching, but tolerant of Whisper errors
        if similarity >= 0.35:  # 🔧 ACCURACY FIX: More tolerant of Whisper variations
            status = "correct"
        elif similarity >= 0.18:  # 🔧 ACCURACY FIX: Wider "close" range for Arabic
            status = "close"  # Hampir benar, tetap advance, warna hijau
        else:
            status = "incorrect"
        
        return {
            "word": expected_word,
            "transcribed": transcribed_word,
            "similarity": similarity,
            "status": status,
            "normalized_match": False
        }

    
    async def get_verse_words_with_position(self, surah_number: int, ayah_number: int) -> List[Dict]:
        """Get words for specific verse WITH position info"""
        cache_key = f"words_{surah_number}_{ayah_number}"
        
        if cache_key in self.cache:
            return self.cache[cache_key]
        
        if not self.supabase_url or not self.service_key:
            return []
        
        try:
            async with httpx.AsyncClient(timeout=5.0) as client:
                response = await client.get(
                    f"{self.supabase_url}/rest/v1/words?"
                    f"surah=eq.{surah_number}&ayah=eq.{ayah_number}"
                    f"&select=id,position,location,word_number,text_uthmani,text_simple,text"
                    f"&order=position.asc,location.asc,word_number.asc,id.asc",
                    headers=self.headers
                )
                
                if response.status_code == 200:
                    words = response.json()
                    
                    result = []
                    for i, w in enumerate(words):
                        position = (w.get("position") or 
                                  w.get("location") or 
                                  w.get("word_number") or 
                                  i + 1)
                        
                        text = (w.get("text_uthmani") or 
                               w.get("text_simple") or 
                               w.get("text") or "")
                        
                        result.append({
                            "position": position,
                            "text": text,
                            "id": w.get("id"),
                        })
                    
                    self.cache[cache_key] = result
                    return result
                else:
                    print(f"Error loading words: {response.status_code}")
                    return []
                    
        except Exception as e:
            print(f"Error loading words for ayah {surah_number}:{ayah_number}: {e}")
            return []
    
    async def get_mushaf_page(self, page_number: int) -> Dict:
        """Load complete Mushaf page from existing 'pages' table"""
        cache_key = f"mushaf_page_{page_number}"
        
        if cache_key in self.cache:
            return self.cache[cache_key]
        
        if not self.supabase_url or not self.service_key:
            return {"page": page_number, "lines": [], "error": "Supabase not configured"}
        
        try:
            async with httpx.AsyncClient(timeout=10.0) as client:
                pages_response = await client.get(
                    f"{self.supabase_url}/rest/v1/pages?"
                    f"page_number=eq.{page_number}"
                    f"&select=page_number,line_number,line_type,is_centered,first_word_id,last_word_id,surah_number"
                    f"&order=line_number.asc",
                    headers=self.headers
                )
                
                if pages_response.status_code != 200:
                    return {"page": page_number, "lines": [], "error": f"Failed: {pages_response.status_code}"}
                
                page_lines = pages_response.json()
                
                if not page_lines:
                    return {"page": page_number, "lines": [], "error": "No data found"}
                
                # Get word IDs
                all_word_ids = []
                for line in page_lines:
                    if line.get('first_word_id'):
                        all_word_ids.append(line['first_word_id'])
                    if line.get('last_word_id'):
                        all_word_ids.append(line['last_word_id'])
                
                if not all_word_ids:
                    return {"page": page_number, "lines": [], "error": "No word IDs"}
                
                min_id = min(all_word_ids)
                max_id = max(all_word_ids)
                
                words_response = await client.get(
                    f"{self.supabase_url}/rest/v1/words?"
                    f"id=gte.{min_id}&id=lte.{max_id}"
                    f"&select=id,surah,ayah,word,text,location"
                    f"&order=id.asc",
                    headers=self.headers
                )
                
                if words_response.status_code != 200:
                    return {"page": page_number, "lines": [], "error": f"Words failed: {words_response.status_code}"}
                
                all_words = {w['id']: w for w in words_response.json()}
                
                lines = []
                for line_info in page_lines:
                    line_number = line_info.get('line_number', 0)
                    first_id = line_info.get('first_word_id')
                    last_id = line_info.get('last_word_id')
                    is_centered = line_info.get('is_centered', 0) == 1
                    
                    line_words = []
                    if first_id and last_id:
                        for word_id in range(first_id, last_id + 1):
                            if word_id in all_words:
                                word = all_words[word_id]
                                line_words.append({
                                    "id": word['id'],
                                    "text": word.get('text', ''),
                                    "surah": word.get('surah'),
                                    "ayah": word.get('ayah'),
                                    "word": word.get('word'),
                                    "location": word.get('location')
                                })
                    
                    lines.append({
                        "line_number": line_number,
                        "is_centered": is_centered,
                        "line_type": line_info.get('line_type', 'normal'),
                        "surah_number": line_info.get('surah_number'),
                        "words": line_words
                    })
                
                result = {
                    "page": page_number,
                    "total_lines": len(lines),
                    "lines": lines,
                    "error": None
                }
                
                self.cache[cache_key] = result
                
                total_words = sum(len(line['words']) for line in lines)
                print(f"[OK] Loaded page {page_number}: {len(lines)} lines, {total_words} words")
                return result
                    
        except Exception as e:
            error_msg = f"Exception: {str(e)}"
            print(f"[ERROR] Loading page {page_number}: {error_msg}")
            return {"page": page_number, "lines": [], "error": error_msg}
    
    async def prefetch_mushaf_pages(self, page_numbers: List[int]):
        """Prefetch multiple pages in parallel"""
        import asyncio
        tasks = [self.get_mushaf_page(page) for page in page_numbers if 1 <= page <= 604]
        await asyncio.gather(*tasks, return_exceptions=True)
        print(f"[OK] Prefetched pages: {page_numbers}")
