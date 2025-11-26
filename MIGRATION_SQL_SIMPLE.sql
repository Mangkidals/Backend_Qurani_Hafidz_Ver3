-- =====================================================
-- COPY THIS TO SUPABASE SQL EDITOR
-- =====================================================
-- Go to: https://supabase.com/dashboard/project/xqguweftjklmzmrwtqet/sql
-- Click "New Query", paste this, then click "Run" (or Ctrl+Enter)
-- =====================================================

-- Add columns for Mushaf page layout
ALTER TABLE words ADD COLUMN IF NOT EXISTS page_number INT;
ALTER TABLE words ADD COLUMN IF NOT EXISTS line_number INT;
ALTER TABLE words ADD COLUMN IF NOT EXISTS position_in_line INT;

-- Add indexes for performance
CREATE INDEX IF NOT EXISTS idx_words_page_line 
ON words(page_number, line_number, position_in_line) 
WHERE page_number IS NOT NULL;

CREATE INDEX IF NOT EXISTS idx_words_page 
ON words(page_number) 
WHERE page_number IS NOT NULL;

-- Create metadata table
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

-- Verify
SELECT 
    COUNT(*) as total_words,
    COUNT(page_number) as words_with_page
FROM words;

-- If you see total_words > 0 and words_with_page = 0, migration succeeded!
-- Next: python populate_page_data.py
