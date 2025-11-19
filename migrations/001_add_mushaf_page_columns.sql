-- Migration: Add Mushaf Page Layout Columns to Words Table
-- Purpose: Enable per-page Mushaf layout verification (like Tarteel)
-- Date: 2024

-- ==============================================================================
-- STEP 1: Add columns to existing 'words' table
-- ==============================================================================

-- Add page_number column (1-604 for Mushaf Madinah)
ALTER TABLE words 
ADD COLUMN IF NOT EXISTS page_number INT;

-- Add line_number column (1-15 lines per page)
ALTER TABLE words 
ADD COLUMN IF NOT EXISTS line_number INT;

-- Add position_in_line column (position of word within the line)
ALTER TABLE words 
ADD COLUMN IF NOT EXISTS position_in_line INT;

COMMENT ON COLUMN words.page_number IS 'Mushaf page number (1-604)';
COMMENT ON COLUMN words.line_number IS 'Line number within page (typically 1-15)';
COMMENT ON COLUMN words.position_in_line IS 'Position of word within the line';

-- ==============================================================================
-- STEP 2: Create indexes for fast page-based queries
-- ==============================================================================

-- Index for loading full pages (most common query)
CREATE INDEX IF NOT EXISTS idx_words_page_line 
ON words(page_number, line_number, position_in_line) 
WHERE page_number IS NOT NULL;

-- Index for page-only queries
CREATE INDEX IF NOT EXISTS idx_words_page 
ON words(page_number) 
WHERE page_number IS NOT NULL;

-- Existing index for surah/ayah queries (keep it)
CREATE INDEX IF NOT EXISTS idx_words_surah_ayah 
ON words(surah, ayah, position);

-- ==============================================================================
-- STEP 3: Create quran_pages table (optional metadata)
-- ==============================================================================

CREATE TABLE IF NOT EXISTS quran_pages (
    page_number INT PRIMARY KEY,
    juz_number INT NOT NULL,
    
    -- First ayah in this page
    first_surah INT NOT NULL,
    first_ayah INT NOT NULL,
    
    -- Last ayah in this page
    last_surah INT NOT NULL,
    last_ayah INT NOT NULL,
    
    -- Metadata
    total_lines INT DEFAULT 15,
    page_type VARCHAR(20) DEFAULT 'normal',  -- 'normal', 'surah_start', 'juz_start'
    
    created_at TIMESTAMPTZ DEFAULT NOW(),
    updated_at TIMESTAMPTZ DEFAULT NOW()
);

COMMENT ON TABLE quran_pages IS 'Metadata for each Mushaf page (604 pages total)';
COMMENT ON COLUMN quran_pages.page_type IS 'Type: normal, surah_start, juz_start';

-- ==============================================================================
-- STEP 4: Sample data structure (for reference)
-- ==============================================================================

-- Example data for Page 1 (Al-Fatihah complete)
-- INSERT INTO quran_pages VALUES 
-- (1, 1, 1, 1, 1, 7, 15, 'surah_start');

-- Example data for Page 2 (Start of Al-Baqarah)
-- INSERT INTO quran_pages VALUES 
-- (2, 1, 2, 1, 2, 5, 15, 'surah_start');

-- ==============================================================================
-- NOTES FOR DATA POPULATION:
-- ==============================================================================
-- 
-- To populate page_number, line_number, position_in_line columns, you can:
-- 
-- Option 1: Import from Quran.com API
--   https://api.quran.com/api/v4/quran/verses/uthmani?page_number=1
-- 
-- Option 2: Import from Tanzil.net
--   https://tanzil.net/docs/download
-- 
-- Option 3: Use existing Mushaf data if available in your system
-- 
-- Example population query (you need actual data):
-- UPDATE words 
-- SET page_number = ?, line_number = ?, position_in_line = ?
-- WHERE id = ?;
-- 
-- ==============================================================================

-- Verify migration
SELECT 
    COUNT(*) as total_words,
    COUNT(page_number) as words_with_page,
    COUNT(DISTINCT page_number) as total_pages
FROM words;

-- Show sample of new columns
SELECT id, surah, ayah, page_number, line_number, position_in_line, 
       LEFT(text_uthmani, 20) as text_preview
FROM words 
WHERE page_number IS NOT NULL
LIMIT 10;
