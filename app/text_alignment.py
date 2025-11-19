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
                data = []  # Initialize data list
                
                for position_col in possible_columns:
                    try:
                        # ✅ FIX: Fetch ALL words using pagination (Supabase has 1000 row default limit)
                        all_data = []
                        offset = 0
                        limit = 1000  # Fetch in batches of 1000
                        
                        while True:
                            response = await client.get(
                                f"{self.supabase_url}/rest/v1/words?surah=eq.{surah_number}&select=*&order=ayah.asc,{position_col}.asc&limit={limit}&offset={offset}",
                                headers=self.headers
                            )
                            
                            if response.status_code == 200:
                                batch = response.json()
                                if not batch:  # No more data
                                    break
                                
                                all_data.extend(batch)
                                print(f"📦 Backend: Fetched batch at offset {offset}, got {len(batch)} words (total: {len(all_data)})")
                                
                                if len(batch) < limit:  # Last batch (partial)
                                    break
                                
                                offset += limit
                            else:
                                print(f"❌ Backend: Failed with '{position_col}' at offset {offset}: {response.status_code}")
                                break
                        
                        if all_data:
                            print(f"✅ Backend: Success with column '{position_col}', total words: {len(all_data)}")
                            data = all_data
                            response = type('Response', (), {'status_code': 200})()  # Mock response
                            break
                        
                    except Exception as e:
                        print(f"❌ Backend: Error with '{position_col}': {e}")
                        continue
                
                if response and response.status_code == 200 and data:
                    # data is already set from pagination loop above
                    
                    # Debug: print structure of first word
                    if data:
                        print(f"📋 First word keys: {list(data[0].keys())}")
                        print(f"📋 First word data: {data[0]}")
                    
                    # Group words by ayah number
                    ayah_words_map = {}
                    for word in data:
                        ayah_num = word['ayah']
                        # Try different possible column names for text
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
                    
                    # Debug: print raw data count
                    print(f"📊 Backend: Received {len(data)} words from database")
                    print(f"📊 Backend: Grouped into {len(verses)} verses")
                    
                    # Debug: check ayah numbers
                    if verses:
                        ayah_numbers = [v['number'] for v in verses]
                        print(f"📊 Backend: Ayah range: {min(ayah_numbers)} to {max(ayah_numbers)}")
                        print(f"📊 Backend: First 5 ayah numbers: {ayah_numbers[:5]}")
                    
                    # Debug: print first few verses
                    print(f"✅ Backend loaded {len(verses)} verses for Surah {surah_number}")
                    for v in verses[:3]:
                        preview = v['text'][:50] if len(v['text']) > 50 else v['text']
                        print(f"  📖 Ayah {v['number']}: {preview}...")
                    
                    # ✅ FIX: Handle Bismillah properly
                    # Check if first verse (ayah 0 or 1) is ONLY Bismillah
                    if surah_number not in [1, 9] and verses:
                        first_verse = verses[0]
                        # Check if first verse is ONLY Bismillah (not part of actual ayah)
                        if first_verse['number'] == 0 or (
                            first_verse['text'].strip() == 'بِسۡمِ ٱللَّهِ ٱلرَّحۡمَٰنِ ٱلرَّحِيمِ' or
                            first_verse['text'].strip() == 'بِسْمِ اللَّهِ الرَّحْمَٰنِ الرَّحِيمِ'
                        ):
                            print(f"🔧 Backend: Removing standalone Bismillah (ayah {first_verse['number']})")
                            verses = verses[1:]
                            # DON'T renumber - ayah numbers from DB are correct!
                        else:
                            print(f"ℹ️ Backend: First verse (ayah {first_verse['number']}) is not standalone Bismillah, keeping it")
                    
                    self.cache[surah_number] = verses
                    return verses
                else:
                    print(f"Backend: All attempts failed, trying fallback to m10_quran_ayah...")
                    return await self._load_surah_from_m10(surah_number)
        
        except Exception as e:
            print(f"Backend: Error loading from words table: {e}")
            print(f"Backend: Trying fallback to m10_quran_ayah...")
            return await self._load_surah_from_m10(surah_number)
    
    async def _load_surah_from_m10(self, surah_number: int) -> List[Dict]:
        """Fallback: Load from m10_quran_ayah table"""
        try:
            async with httpx.AsyncClient() as client:
                # ✅ FIX: Fetch with pagination for fallback table too
                all_data = []
                offset = 0
                limit = 1000
                
                while True:
                    response = await client.get(
                        f"{self.supabase_url}/rest/v1/m10_quran_ayah?surah_id=eq.{surah_number}&select=*&order=ayah.asc&limit={limit}&offset={offset}",
                        headers=self.headers
                    )
                    
                    if response.status_code == 200:
                        batch = response.json()
                        if not batch:
                            break
                        all_data.extend(batch)
                        if len(batch) < limit:
                            break
                        offset += limit
                    else:
                        break
                
                if all_data:
                    data = all_data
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
                    
                    # Handle Bismillah for fallback (same logic)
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
                - strict: Only remove tashkeel, keep letter variations (more accurate)
                - loose: Also normalize letter variations (for fallback matching)
        """
        # Remove Arabic diacritics (tashkeel) - ALWAYS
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
        
        # 🔒 STRICT MODE: Keep letter variations (better accuracy)
        if mode == "strict":
            # Only remove extra whitespace
            text = ' '.join(text.split())
            return text.strip()
        
        # 🔓 LOOSE MODE: Normalize letter variations (for fallback)
        # Only use this when strict matching fails!
        if mode == "loose":
            text = text.replace('أ', 'ا')  # Hamza on alif -> alif
            text = text.replace('إ', 'ا')  # Hamza under alif -> alif
            text = text.replace('آ', 'ا')  # Alif madda -> alif
            text = text.replace('ة', 'ه')  # Ta marbuta -> ha
            text = text.replace('ى', 'ي')  # Alif maqsura -> ya
        
        # Remove extra whitespace
        text = ' '.join(text.split())
        
        return text.strip()
    
    def calculate_similarity(self, str1: str, str2: str, use_loose: bool = False) -> float:
        """
        Calculate similarity ratio between two strings using Levenshtein distance
        Returns value between 0 and 1
        
        Args:
            str1: First string
            str2: Second string
            use_loose: If True, use loose normalization (for fallback)
        """
        mode = "loose" if use_loose else "strict"
        str1_normalized = self.normalize_arabic(str1, mode=mode)
        str2_normalized = self.normalize_arabic(str2, mode=mode)
        
        ratio = SequenceMatcher(None, str1_normalized, str2_normalized).ratio()
        
        # Debug logging untuk similarity rendah
        if ratio < 0.3:
            print(f"  🔍 LOW SIMILARITY: '{str1}' vs '{str2}'")
            print(f"     Normalized: '{str1_normalized}' vs '{str2_normalized}' → {ratio:.2f}")
        
        return ratio
    
    async def get_surah_verses(self, surah_number: int) -> List[Dict]:
        """Get verses for a specific surah"""
        return await self._load_surah_from_supabase(surah_number)
    
    def align_words(self, transcribed_text: str, reference_text: str) -> Dict:
        """
        Align transcribed words with reference text and determine match status
        
        Returns:
            Dict with words and their match status (matched, mismatched, skipped)
        """
        # Normalize both texts (using STRICT mode for better accuracy)
        transcribed_norm = self.normalize_arabic(transcribed_text, mode="strict")
        reference_norm = self.normalize_arabic(reference_text, mode="strict")
        
        # Split into words
        transcribed_words = transcribed_norm.split()
        reference_words = reference_norm.split()
        
        # Align words
        result_words = []
        
        for i, ref_word in enumerate(reference_words):
            if i < len(transcribed_words):
                trans_word = transcribed_words[i]
                similarity = self.calculate_similarity(trans_word, ref_word)
                
                # Determine status based on similarity threshold (LOWERED for easier matching)
                if similarity >= 0.35:
                    status = "matched"
                elif similarity >= 0.20:
                    status = "mismatched"
                else:
                    status = "skipped"
            else:
                # Word was skipped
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
        """
        Calculate overall accuracy metrics from alignment results
        """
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
        
        Args:
            transcribed_word: Word from speech recognition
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
        # Normalize both words (strict mode for accuracy)
        trans_norm = self.normalize_arabic(transcribed_word, mode="strict")
        exp_norm = self.normalize_arabic(expected_word, mode="strict")
        
        # Calculate similarity
        similarity = self.calculate_similarity(trans_norm, exp_norm)
        
        # Determine status based on threshold (LOWERED for easier matching)
        if similarity >= 0.50:
            status = "correct"
        elif similarity >= 0.30:
            status = "close"  # Hampir benar, bisa retry
        else:
            status = "incorrect"
        
        return {
            "word": expected_word,
            "transcribed": transcribed_word,
            "similarity": similarity,
            "status": status,
            "normalized_match": trans_norm == exp_norm
        }
    
    async def get_verse_words_with_position(self, surah_number: int, ayah_number: int) -> List[Dict]:
        """
        Get words for specific verse WITH position info from database
        Optimized for per-word verification
        
        Args:
            surah_number: Surah number (1-114)
            ayah_number: Ayah number
        
        Returns:
            [
                {"position": 1, "text": "بِسْمِ", "id": 1},
                {"position": 2, "text": "اللَّهِ", "id": 2},
                ...
            ]
        """
        cache_key = f"words_{surah_number}_{ayah_number}"
        
        # Check cache first
        if cache_key in self.cache:
            return self.cache[cache_key]
        
        if not self.supabase_url or not self.service_key:
            print("Warning: Supabase not configured")
            return []
        
        try:
            async with httpx.AsyncClient(timeout=5.0) as client:
                # Query words for specific ayah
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
                        # Try to get position from various column names
                        position = (w.get("position") or 
                                  w.get("location") or 
                                  w.get("word_number") or 
                                  i + 1)
                        
                        # Get text from various column names
                        text = (w.get("text_uthmani") or 
                               w.get("text_simple") or 
                               w.get("text") or "")
                        
                        result.append({
                            "position": position,
                            "text": text,
                            "id": w.get("id"),
                        })
                    
                    # Cache result
                    self.cache[cache_key] = result
                    return result
                else:
                    print(f"Error loading words: {response.status_code}")
                    return []
                    
        except Exception as e:
            print(f"Error loading words for ayah {surah_number}:{ayah_number}: {e}")
            return []
    
    async def get_mushaf_page(self, page_number: int) -> Dict:
        """
        Load complete Mushaf page from existing 'pages' table
        Optimized for Tarteel-like sliding pages
        
        Args:
            page_number: Page number (1-604 for Mushaf Madinah)
        
        Returns:
            {
                "page": 2,
                "total_lines": 15,
                "lines": [
                    {
                        "line_number": 1,
                        "is_centered": false,
                        "words": [{"id": 1, "text": "...", "surah": 1, "ayah": 1}]
                    }
                ],
                "error": None
            }
        """
        cache_key = f"mushaf_page_{page_number}"
        
        # Check cache first
        if cache_key in self.cache:
            print(f"[Cache HIT] Page {page_number}")
            return self.cache[cache_key]
        
        if not self.supabase_url or not self.service_key:
            return {"page": page_number, "lines": [], "error": "Supabase not configured"}
        
        try:
            async with httpx.AsyncClient(timeout=10.0) as client:
                # Query pages table untuk get line info
                pages_response = await client.get(
                    f"{self.supabase_url}/rest/v1/pages?"
                    f"page_number=eq.{page_number}"
                    f"&select=page_number,line_number,line_type,is_centered,first_word_id,last_word_id,surah_number"
                    f"&order=line_number.asc",
                    headers=self.headers
                )
                
                if pages_response.status_code != 200:
                    return {
                        "page": page_number,
                        "lines": [],
                        "error": f"Failed to load page info: {pages_response.status_code}"
                    }
                
                page_lines = pages_response.json()
                
                if not page_lines:
                    return {
                        "page": page_number,
                        "lines": [],
                        "error": "No data found for this page"
                    }
                
                # Load semua words untuk page ini
                # Get min and max word IDs
                all_word_ids = []
                for line in page_lines:
                    if line.get('first_word_id'):
                        all_word_ids.append(line['first_word_id'])
                    if line.get('last_word_id'):
                        all_word_ids.append(line['last_word_id'])
                
                if not all_word_ids:
                    return {
                        "page": page_number,
                        "lines": [],
                        "error": "No word IDs found for this page"
                    }
                
                min_id = min(all_word_ids)
                max_id = max(all_word_ids)
                
                # Load words in range
                words_response = await client.get(
                    f"{self.supabase_url}/rest/v1/words?"
                    f"id=gte.{min_id}&id=lte.{max_id}"
                    f"&select=id,surah,ayah,word,text,location"
                    f"&order=id.asc",
                    headers=self.headers
                )
                
                if words_response.status_code != 200:
                    return {
                        "page": page_number,
                        "lines": [],
                        "error": f"Failed to load words: {words_response.status_code}"
                    }
                
                all_words = {w['id']: w for w in words_response.json()}
                
                # Build lines structure
                lines = []
                for line_info in page_lines:
                    line_number = line_info.get('line_number', 0)
                    first_id = line_info.get('first_word_id')
                    last_id = line_info.get('last_word_id')
                    is_centered = line_info.get('is_centered', 0) == 1
                    
                    # Get words for this line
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
                
                # Cache result
                self.cache[cache_key] = result
                
                total_words = sum(len(line['words']) for line in lines)
                print(f"[OK] Loaded page {page_number}: {len(lines)} lines, {total_words} words")
                return result
                    
        except Exception as e:
            error_msg = f"Exception: {str(e)}"
            print(f"[ERROR] Loading page {page_number}: {error_msg}")
            return {"page": page_number, "lines": [], "error": error_msg}
    
    async def prefetch_mushaf_pages(self, page_numbers: List[int]):
        """
        Prefetch multiple pages in parallel (for smooth page transitions)
        
        Args:
            page_numbers: List of page numbers to prefetch
        """
        import asyncio
        
        tasks = [self.get_mushaf_page(page) for page in page_numbers if 1 <= page <= 604]
        await asyncio.gather(*tasks, return_exceptions=True)
        print(f"[OK] Prefetched pages: {page_numbers}")
