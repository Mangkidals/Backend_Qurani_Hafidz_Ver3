# 🚀 Langkah Migrasi Database - CEPAT!

## Step 1: Buka Supabase SQL Editor (1 menit)

**Link Direct:**
```
https://supabase.com/dashboard/project/xqguweftjklmzmrwtqet/sql
```

## Step 2: Copy SQL Ini ke Editor (30 detik)

```sql
ALTER TABLE words ADD COLUMN IF NOT EXISTS page_number INT;
ALTER TABLE words ADD COLUMN IF NOT EXISTS line_number INT;
ALTER TABLE words ADD COLUMN IF NOT EXISTS position_in_line INT;

CREATE INDEX IF NOT EXISTS idx_words_page_line 
ON words(page_number, line_number, position_in_line) 
WHERE page_number IS NOT NULL;

CREATE INDEX IF NOT EXISTS idx_words_page 
ON words(page_number) 
WHERE page_number IS NOT NULL;

CREATE TABLE IF NOT EXISTS quran_pages (
    page_number INT PRIMARY KEY,
    juz_number INT NOT NULL,
    first_surah INT NOT NULL,
    first_ayah INT NOT NULL,
    last_surah INT NOT NULL,
    last_ayah INT NOT NULL,
    total_lines INT DEFAULT 15,
    page_type VARCHAR(20) DEFAULT 'normal',
    created_at TIMESTAMPTZ DEFAULT NOW(),
    updated_at TIMESTAMPTZ DEFAULT NOW()
);
```

## Step 3: Click "RUN" (atau Ctrl+Enter)

Tunggu sampe muncul "Success" atau "Query complete"

## Step 4: Run Populate Script

```bash
cd backend_cuda_qurani
python populate_page_data.py
```

Pilih **OPTION 2** untuk populate ALL 604 pages (10-20 menit)

## DONE!

Kalau udah selesai, backend siap untuk load halaman Mushaf.

---

**Atau file SQL sudah ready di:**
`backend_cuda_qurani/MIGRATION_SQL_SIMPLE.sql`
