# 📖 Implementasi Verifikasi Per-Kata dengan Layout Halaman Mushaf Utsmani

## 🎯 Overview

Sistem verifikasi bacaan Quran yang menggunakan layout **per-halaman Mushaf Utsmani** (seperti Tarteel), dengan verifikasi **per-kata** real-time.

### Fitur Utama:
- ✅ Layout 604 halaman Mushaf Madinah
- ✅ Verifikasi per-kata (bukan per-ayat)
- ✅ Swipe antar halaman (seperti baca Quran fisik)
- ✅ Prefetching untuk smooth transition
- ✅ Caching untuk performance optimal

---

## 📊 Struktur Database

### Tabel: `words` (Existing - dengan tambahan kolom)

```sql
-- Kolom existing:
- id (PRIMARY KEY)
- surah (INT)
- ayah (INT)
- position / location / word_number (INT)
- text_uthmani (TEXT)
- text_simple (TEXT)

-- Kolom BARU (untuk Mushaf layout):
- page_number (INT)         -- 1-604
- line_number (INT)          -- 1-15
- position_in_line (INT)     -- 1-n
```

### Tabel: `quran_pages` (Optional - metadata)

```sql
- page_number (PRIMARY KEY)  -- 1-604
- juz_number (INT)
- first_surah, first_ayah
- last_surah, last_ayah
- total_lines (INT)
- page_type (VARCHAR)
```

---

## 🚀 Backend Implementation

### 1. Methods Yang Sudah Ditambahkan

#### `align_single_word()`
```python
result = text_aligner.align_single_word(
    transcribed_word="بسم",
    expected_word="بِسْمِ"
)
# Returns: {
#   "status": "correct",
#   "similarity": 0.95,
#   "normalized_match": True
# }
```

#### `get_verse_words_with_position()`
```python
words = await text_aligner.get_verse_words_with_position(
    surah_number=1,
    ayah_number=1
)
# Returns: [
#   {"position": 1, "text": "بِسْمِ", "id": 1},
#   {"position": 2, "text": "اللَّهِ", "id": 2},
#   ...
# ]
```

#### `get_mushaf_page()`
```python
page_data = await text_aligner.get_mushaf_page(page_number=1)
# Returns: {
#   "page": 1,
#   "total_words": 60,
#   "words": [...],
#   "lines": {
#     1: [word1, word2, ...],
#     2: [word5, word6, ...],
#     ...
#   },
#   "error": None
# }
```

#### `prefetch_mushaf_pages()`
```python
await text_aligner.prefetch_mushaf_pages([2, 3, 4])
# Prefetch pages 2, 3, 4 untuk smooth swiping
```

---

## 📝 Migrasi Database

### Opsi 1: Jalankan Migration Script

```bash
# Run migration SQL
psql -U your_user -d your_database -f migrations/001_add_mushaf_page_columns.sql
```

atau via Supabase Dashboard:
1. Buka SQL Editor di Supabase
2. Copy-paste isi file `migrations/001_add_mushaf_page_columns.sql`
3. Run query

### Opsi 2: Populate Data Halaman

Jika tabel `words` sudah punya data tapi belum ada `page_number`:

**Sumber Data Mushaf:**
1. **Quran.com API**: https://api.quran.com/api/v4/quran/verses/uthmani?page_number=1
2. **Tanzil.net**: https://tanzil.net/docs/download
3. **Data existing**: Jika Anda sudah punya data Mushaf

**Script Python untuk populate (contoh):**

```python
import httpx
import asyncpg

async def populate_page_data():
    # Connect to database
    conn = await asyncpg.connect('postgresql://user:pass@host/db')
    
    # Fetch dari Quran.com API atau source lain
    for page in range(1, 605):
        response = await httpx.get(
            f'https://api.quran.com/api/v4/quran/verses/uthmani',
            params={'page_number': page}
        )
        data = response.json()
        
        # Update words table
        for verse in data['verses']:
            for word in verse['words']:
                await conn.execute('''
                    UPDATE words 
                    SET page_number = $1, 
                        line_number = $2, 
                        position_in_line = $3
                    WHERE surah = $4 
                      AND ayah = $5 
                      AND position = $6
                ''', page, word['line'], word['position_in_line'],
                     verse['surah'], verse['ayah'], word['position'])
        
        print(f'✅ Updated page {page}/604')
    
    await conn.close()
```

---

## 🧪 Testing Backend

### Test 1: Load Single Page

```python
# Test di Python console atau notebook
import asyncio
from app.text_alignment import TextAligner

async def test_page_load():
    aligner = TextAligner()
    
    # Load page 1
    page_data = await aligner.get_mushaf_page(1)
    
    print(f"Page: {page_data['page']}")
    print(f"Total words: {page_data['total_words']}")
    print(f"Error: {page_data['error']}")
    
    if page_data['words']:
        print(f"First word: {page_data['words'][0]}")

asyncio.run(test_page_load())
```

### Test 2: Per-Word Comparison

```python
async def test_word_comparison():
    aligner = TextAligner()
    
    result = aligner.align_single_word(
        transcribed_word="بسم الله",
        expected_word="بِسْمِ اللَّهِ"
    )
    
    print(f"Status: {result['status']}")
    print(f"Similarity: {result['similarity']}")

asyncio.run(test_word_comparison())
```

### Test 3: Prefetching

```python
import time

async def test_prefetch():
    aligner = TextAligner()
    
    # Load page 1 (cold cache)
    start = time.time()
    page1 = await aligner.get_mushaf_page(1)
    print(f"Page 1 (cold): {(time.time() - start)*1000:.0f}ms")
    
    # Prefetch pages 2-5
    await aligner.prefetch_mushaf_pages([2, 3, 4, 5])
    
    # Load page 2 (should be cached)
    start = time.time()
    page2 = await aligner.get_mushaf_page(2)
    print(f"Page 2 (cached): {(time.time() - start)*1000:.0f}ms")

asyncio.run(test_prefetch())
```

---

## ⚡ Performance Expectations

### Tanpa Kolom page_number (Fallback Mode):
- Load halaman: Error atau empty
- Message: "Database might need migration to add page columns"

### Dengan Kolom page_number + Data Populated:
- **First load** (cold cache): 20-50ms
- **Subsequent load** (cached): 1-5ms
- **Prefetch**: Background, tidak block user

### Dengan Index:
- Query speed: 5-10ms (bahkan tanpa cache)

---

## 🔄 Integration Flow

### 1. User Opens Page
```
User → Frontend → WebSocket: {"type": "load_page", "page": 1}
         ↓
Backend → get_mushaf_page(1)
         ↓
Database → SELECT * FROM words WHERE page_number = 1
         ↓
Backend → Prefetch pages [2, 3] in background
         ↓
Frontend ← {"type": "page_loaded", "page_data": {...}}
```

### 2. User Recites Word
```
User speaks → Audio → WebSocket: {"type": "audio", "data": "..."}
         ↓
Backend → Whisper transcribe → "بسم"
         ↓
Backend → align_single_word("بسم", "بِسْمِ")
         ↓
Backend → {"status": "correct", "similarity": 0.95}
         ↓
Frontend ← {"type": "word_feedback", "status": "correct"}
         ↓
Frontend → Highlight word GREEN ✅
```

### 3. User Swipes to Next Page
```
User swipes left → Frontend → {"type": "navigate_page", "direction": "next"}
         ↓
Backend → get_mushaf_page(2)  // Already cached!
         ↓
Frontend ← {"type": "page_changed", "page_data": {...}}
         ↓
Frontend → Render page 2 (instant!)
```

---

## 📱 Frontend Integration (Flutter)

### Required Changes:

1. **PageView Widget**: 604 pages swipeable
2. **Word highlighting**: Real-time status per word
3. **WebSocket handlers**: Handle `word_feedback` messages
4. **Caching**: Store loaded pages in memory

### Sample Code:

```dart
// WebSocket message handler
void handleWebSocketMessage(Map<String, dynamic> data) {
  switch (data['type']) {
    case 'page_loaded':
      setState(() {
        pageCache[data['page']] = data['page_data'];
      });
      break;
      
    case 'word_feedback':
      setState(() {
        wordStatus[data['word_id']] = data['status'];
      });
      break;
  }
}

// Send audio
void sendAudioChunk(Uint8List audioData) {
  final base64Audio = base64Encode(audioData);
  channel.sink.add(jsonEncode({
    'type': 'audio',
    'data': base64Audio,
  }));
}
```

---

## 🛠️ Troubleshooting

### Error: "No data found for this page"

**Cause**: Kolom `page_number` belum ada atau belum di-populate

**Solution**:
1. Run migration script
2. Populate data dengan script Python atau manual update

### Error: "Supabase not configured"

**Cause**: Environment variables tidak set

**Solution**:
```bash
# Set di .env
SUPABASE_URL=https://your-project.supabase.co
SUPABASE_SERVICE_KEY=your-service-key
```

### Slow Loading

**Cause**: Tidak ada index atau terlalu banyak data

**Solution**:
1. Create indexes (sudah ada di migration script)
2. Enable caching
3. Use prefetching

---

## 📈 Next Steps

### Phase 1: Database Setup ✅
- [x] Add columns to `words` table
- [x] Create migration script
- [x] Add backend methods

### Phase 2: Data Population ⏳
- [ ] Populate `page_number`, `line_number`, `position_in_line`
- [ ] Verify data accuracy
- [ ] Create sample test data

### Phase 3: WebSocket Implementation ⏳
- [ ] Add `/ws/recite_mushaf` endpoint
- [ ] Implement per-word verification flow
- [ ] Add page navigation handling

### Phase 4: Frontend ⏳
- [ ] Create PageView with 604 pages
- [ ] Implement Mushaf-style layout
- [ ] Add word highlighting
- [ ] Test swipe gestures

### Phase 5: Testing & Optimization ⏳
- [ ] Performance testing
- [ ] User testing
- [ ] Bug fixes
- [ ] Documentation

---

## 📚 Resources

- **Quran.com API**: https://api.quran.com/api/v4/docs
- **Tanzil Project**: https://tanzil.net
- **Mushaf Madinah**: 604 pages standard
- **Tarteel App**: Reference for UX

---

## 💡 Tips

1. **Start Small**: Test dengan 1-2 halaman dulu
2. **Use Caching**: Maksimalkan penggunaan cache
3. **Prefetch Smart**: Load adjacent pages saja
4. **Monitor Performance**: Track loading time
5. **User Testing**: Dapatkan feedback dari user

---

## ❓ FAQ

**Q: Harus populate semua 604 halaman?**
A: Tidak, bisa mulai dari beberapa halaman untuk testing (misalnya halaman 1-10).

**Q: Bisa pakai API lain untuk data?**
A: Ya, bisa dari Quran.com, Tanzil.net, atau source lain, tapi harus import ke database Anda sendiri.

**Q: Kalau database belum punya kolom page_number?**
A: Backend akan return error message. Jalankan migration script dulu.

**Q: Berapa lama populate 604 halaman?**
A: Tergantung cara populate, bisa 10 menit - 1 jam (jika ada script otomatis).

---

Selamat mengimplementasikan! 🚀📖
