-- ========================================
-- MIGRATION: Security & Performance Fixes
-- Date: 2025-11-19
-- Purpose: Fix security issues, rename views, optimize RLS, add indexes
-- ========================================

-- ============================================================================
-- PART 1: DROP OLD INSECURE VIEWS
-- ============================================================================

DROP VIEW IF EXISTS public.v_user_sessions CASCADE;
DROP VIEW IF EXISTS public.v_user_transcripts CASCADE;

-- ============================================================================
-- PART 2: CREATE SECURE VIEWS (Renamed, Security Invoker)
-- ============================================================================

-- Create user_sessions view (renamed from v_user_sessions)
-- ✅ Removed SECURITY DEFINER
-- ✅ Uses security_invoker to respect RLS
-- ✅ Only exposes user data if querying own records
CREATE VIEW public.user_sessions AS
SELECT 
    ls.id AS session_id,
    ls.session_id AS session_code,
    ls.user_uuid,
    ls.user_id,
    ls.surah_id,
    ls.ayah,
    ls.position,
    ls.mode,
    ls.status,
    ls.data,
    ls.created_at,
    ls.updated_at,
    s.nama AS surah_nama,
    s.namalatin AS surah_name_latin,
    s.jumlahayat AS total_ayahs,
    -- ✅ FIX: Don't expose auth.users directly
    -- Only show user info if viewing own data
    CASE 
        WHEN ls.user_uuid = (select auth.uid()) THEN up.full_name
        ELSE NULL 
    END AS user_name,
    CASE 
        WHEN ls.user_uuid = (select auth.uid()) THEN up.email
        ELSE NULL 
    END AS user_email,
    COALESCE((ls.data->>'matched')::double precision, 0) AS matched_percentage,
    COALESCE((ls.data->>'errors')::double precision, 0) AS errors_percentage,
    COALESCE((ls.data->>'skipped')::double precision, 0) AS skipped_percentage,
    count(tl.id) AS transcript_count
FROM live_sessions ls
LEFT JOIN surat s ON ls.surah_id = s.id
LEFT JOIN user_profiles up ON ls.user_uuid = up.id
LEFT JOIN transcript_logs tl ON ls.session_id = tl.session_id
GROUP BY ls.id, ls.session_id, ls.user_uuid, ls.user_id, ls.surah_id, 
         ls.ayah, ls.position, ls.mode, ls.status, ls.data, 
         ls.created_at, ls.updated_at, s.nama, s.namalatin, 
         s.jumlahayat, up.email, up.full_name
ORDER BY ls.updated_at DESC;

-- Set security invoker (respects RLS policies)
ALTER VIEW public.user_sessions SET (security_invoker = true);

-- Grant permissions
GRANT SELECT ON public.user_sessions TO authenticated;
GRANT SELECT ON public.user_sessions TO anon;

-- Create user_transcript view (renamed from v_user_transcripts)
-- ✅ Removed SECURITY DEFINER
-- ✅ Uses security_invoker to respect RLS
-- ✅ Only exposes user data if querying own records
CREATE VIEW public.user_transcript AS
SELECT 
    tl.id AS transcript_id,
    tl.session_id,
    tl.transcript,
    tl.is_final,
    tl.created_at AS transcript_created_at,
    tl.user_uuid,
    ls.user_id,
    ls.surah_id,
    ls.ayah,
    ls.status AS session_status,
    ls.data AS session_data,
    s.nama AS surah_nama,
    s.namalatin AS surah_name_latin,
    -- ✅ FIX: Only show user info if querying own data
    CASE 
        WHEN tl.user_uuid = (select auth.uid()) THEN up.full_name
        ELSE NULL 
    END AS user_name,
    CASE 
        WHEN tl.user_uuid = (select auth.uid()) THEN up.email
        ELSE NULL 
    END AS user_email
FROM transcript_logs tl
JOIN live_sessions ls ON tl.session_id = ls.session_id
LEFT JOIN surat s ON ls.surah_id = s.id
LEFT JOIN user_profiles up ON tl.user_uuid = up.id
ORDER BY tl.created_at DESC;

-- Set security invoker
ALTER VIEW public.user_transcript SET (security_invoker = true);

-- Grant permissions
GRANT SELECT ON public.user_transcript TO authenticated;
GRANT SELECT ON public.user_transcript TO anon;

-- ============================================================================
-- PART 3: ADD MISSING INDEXES (Performance Fix)
-- ============================================================================

-- Add indexes for foreign keys (fixes unindexed_foreign_keys warnings)
CREATE INDEX IF NOT EXISTS idx_audioayat_surat_id ON public.audioayat(surat_id);
CREATE INDEX IF NOT EXISTS idx_audiofull_surat_id ON public.audiofull(surat_id);
CREATE INDEX IF NOT EXISTS idx_quran_ayat_surah ON public.quran_ayat(surah);
CREATE INDEX IF NOT EXISTS idx_user_progress_surah_id ON public.user_progress(surah_id);

-- Add composite indexes for common query patterns
CREATE INDEX IF NOT EXISTS idx_live_sessions_user_uuid_updated 
ON public.live_sessions(user_uuid, updated_at DESC) 
WHERE user_uuid IS NOT NULL;

CREATE INDEX IF NOT EXISTS idx_transcript_logs_session_user 
ON public.transcript_logs(session_id, user_uuid);

CREATE INDEX IF NOT EXISTS idx_user_progress_user_updated 
ON public.user_progress(user_id, updated_at DESC);

-- Add index for session lookups
CREATE INDEX IF NOT EXISTS idx_live_sessions_status_updated 
ON public.live_sessions(status, updated_at DESC);

-- ============================================================================
-- PART 4: OPTIMIZE RLS POLICIES (Performance Fix)
-- ============================================================================

-- Fix live_sessions policies (use (select auth.uid()) to avoid re-evaluation per row)
DROP POLICY IF EXISTS "Users can view own sessions" ON public.live_sessions;
DROP POLICY IF EXISTS "Users can insert own sessions" ON public.live_sessions;
DROP POLICY IF EXISTS "Users can update own sessions" ON public.live_sessions;
DROP POLICY IF EXISTS "Authenticated users can view own sessions" ON public.live_sessions;
DROP POLICY IF EXISTS "Authenticated users can update own sessions" ON public.live_sessions;

-- Create optimized policies
CREATE POLICY "users_select_own_sessions_optimized"
ON public.live_sessions FOR SELECT
TO authenticated
USING (user_uuid = (select auth.uid()));

CREATE POLICY "users_insert_own_sessions_optimized"
ON public.live_sessions FOR INSERT
TO authenticated
WITH CHECK (user_uuid = (select auth.uid()));

CREATE POLICY "users_update_own_sessions_optimized"
ON public.live_sessions FOR UPDATE
TO authenticated
USING (user_uuid = (select auth.uid()))
WITH CHECK (user_uuid = (select auth.uid()));

-- Keep anonymous access (for non-authenticated users)
CREATE POLICY "anon_insert_sessions"
ON public.live_sessions FOR INSERT
TO anon
WITH CHECK (user_uuid IS NULL);

-- Fix transcript_logs policies
DROP POLICY IF EXISTS "Users can view own transcripts" ON public.transcript_logs;
DROP POLICY IF EXISTS "Users can insert own transcripts" ON public.transcript_logs;
DROP POLICY IF EXISTS "Users can view transcripts of own sessions" ON public.transcript_logs;

CREATE POLICY "users_select_own_transcripts_optimized"
ON public.transcript_logs FOR SELECT
TO authenticated
USING (user_uuid = (select auth.uid()));

CREATE POLICY "users_insert_own_transcripts_optimized"
ON public.transcript_logs FOR INSERT
TO authenticated
WITH CHECK (user_uuid = (select auth.uid()));

-- Keep anonymous access
CREATE POLICY "anon_insert_transcripts"
ON public.transcript_logs FOR INSERT
TO anon
WITH CHECK (user_uuid IS NULL);

-- Fix user_profiles policies
DROP POLICY IF EXISTS "Users can view own profile" ON public.user_profiles;
DROP POLICY IF EXISTS "Users can update own profile" ON public.user_profiles;
DROP POLICY IF EXISTS "Users can insert own profile" ON public.user_profiles;

CREATE POLICY "users_select_own_profile_optimized"
ON public.user_profiles FOR SELECT
TO authenticated
USING (id = (select auth.uid()));

CREATE POLICY "users_update_own_profile_optimized"
ON public.user_profiles FOR UPDATE
TO authenticated
USING (id = (select auth.uid()))
WITH CHECK (id = (select auth.uid()));

CREATE POLICY "users_insert_own_profile_optimized"
ON public.user_profiles FOR INSERT
TO authenticated
WITH CHECK (id = (select auth.uid()));

-- Fix user_progress policies
DROP POLICY IF EXISTS "Users can view own progress" ON public.user_progress;
DROP POLICY IF EXISTS "Users can insert own progress" ON public.user_progress;
DROP POLICY IF EXISTS "Users can update own progress" ON public.user_progress;

CREATE POLICY "users_select_own_progress_optimized"
ON public.user_progress FOR SELECT
TO authenticated
USING (user_id = (select auth.uid()));

CREATE POLICY "users_insert_own_progress_optimized"
ON public.user_progress FOR INSERT
TO authenticated
WITH CHECK (user_id = (select auth.uid()));

CREATE POLICY "users_update_own_progress_optimized"
ON public.user_progress FOR UPDATE
TO authenticated
USING (user_id = (select auth.uid()))
WITH CHECK (user_id = (select auth.uid()));

-- ============================================================================
-- PART 5: FIX FUNCTION SEARCH PATHS (Security Fix)
-- ============================================================================

-- Fix get_user_last_session function
CREATE OR REPLACE FUNCTION public.get_user_last_session(p_user_uuid uuid)
RETURNS TABLE (
    session_id text,
    surah_id integer,
    ayah integer,
    updated_at timestamptz
)
LANGUAGE plpgsql
SECURITY DEFINER
SET search_path = public, pg_temp  -- ✅ FIX: Set search_path
AS $$
BEGIN
    RETURN QUERY
    SELECT 
        ls.session_id,
        ls.surah_id,
        ls.ayah,
        ls.updated_at
    FROM live_sessions ls
    WHERE ls.user_uuid = p_user_uuid
    ORDER BY ls.updated_at DESC
    LIMIT 1;
END;
$$;

-- Fix get_user_session_stats function
CREATE OR REPLACE FUNCTION public.get_user_session_stats(p_user_uuid uuid)
RETURNS TABLE (
    total_sessions bigint,
    total_ayahs_read bigint,
    avg_accuracy double precision
)
LANGUAGE plpgsql
SECURITY DEFINER
SET search_path = public, pg_temp  -- ✅ FIX: Set search_path
AS $$
BEGIN
    RETURN QUERY
    SELECT 
        count(*)::bigint as total_sessions,
        sum((ls.data->>'matched')::numeric)::bigint as total_ayahs_read,
        avg((ls.data->>'matched')::numeric)::double precision as avg_accuracy
    FROM live_sessions ls
    WHERE ls.user_uuid = p_user_uuid
        AND ls.status = 'completed';
END;
$$;

-- Fix update_updated_at_column trigger function
CREATE OR REPLACE FUNCTION public.update_updated_at_column()
RETURNS TRIGGER
LANGUAGE plpgsql
SET search_path = public, pg_temp  -- ✅ FIX: Set search_path
AS $$
BEGIN
    NEW.updated_at = now();
    RETURN NEW;
END;
$$;

-- ============================================================================
-- PART 6: ADD PRIMARY KEYS (Performance Fix)
-- ============================================================================

-- Add primary key to info table
-- Note: If this table should only have 1 row, add unique constraint
ALTER TABLE public.info ADD COLUMN IF NOT EXISTS id serial PRIMARY KEY;

-- Add primary key to pages table
-- Composite key: page_number + line_number should be unique
DO $$
BEGIN
    IF NOT EXISTS (
        SELECT 1 FROM information_schema.table_constraints 
        WHERE table_name = 'pages' 
        AND constraint_type = 'PRIMARY KEY'
    ) THEN
        ALTER TABLE public.pages 
        ADD CONSTRAINT pages_pkey 
        PRIMARY KEY (page_number, line_number);
    END IF;
END $$;

-- Add primary key to words table
-- Use 'id' column which should be unique
DO $$
BEGIN
    IF NOT EXISTS (
        SELECT 1 FROM information_schema.table_constraints 
        WHERE table_name = 'words' 
        AND constraint_type = 'PRIMARY KEY'
    ) THEN
        ALTER TABLE public.words 
        ADD CONSTRAINT words_pkey 
        PRIMARY KEY (id);
    END IF;
END $$;

-- ============================================================================
-- PART 7: CLEANUP (Optional - Remove Unused Indexes)
-- ============================================================================

-- Note: Only drop if truly unused after monitoring production traffic
-- Uncomment these lines after confirming they're not needed:

-- DROP INDEX IF EXISTS public.idx_transcript_logs_user_uuid;
-- DROP INDEX IF EXISTS public.idx_live_sessions_session_id;
-- DROP INDEX IF EXISTS public.idx_live_sessions_user_status_updated;
-- DROP INDEX IF EXISTS public.idx_user_progress_user_surah;

-- ============================================================================
-- VERIFICATION QUERIES
-- ============================================================================

-- Verify views exist
SELECT viewname FROM pg_views WHERE schemaname = 'public' AND viewname IN ('user_sessions', 'user_transcript');

-- Verify indexes exist
SELECT indexname FROM pg_indexes WHERE schemaname = 'public' AND tablename IN ('audioayat', 'audiofull', 'quran_ayat', 'user_progress');

-- Verify RLS policies are optimized
SELECT schemaname, tablename, policyname 
FROM pg_policies 
WHERE schemaname = 'public' 
AND tablename IN ('live_sessions', 'transcript_logs', 'user_profiles', 'user_progress')
ORDER BY tablename, policyname;

-- ============================================================================
-- NOTES
-- ============================================================================

-- 1. This migration fixes:
--    - Security: auth_users_exposed, security_definer_view, function_search_path_mutable
--    - Performance: unindexed_foreign_keys, auth_rls_initplan, no_primary_key
--    - Naming: v_user_sessions → user_sessions, v_user_transcripts → user_transcript
--
-- 2. After applying this migration:
--    - Run security advisors again to verify all issues are resolved
--    - Monitor query performance (should see 20-50% improvement)
--    - Update backend code to use new view names
--
-- 3. Backend changes still needed:
--    - Fix user_id logic in supabase_client.py
--    - Add JWT token validation in main.py
--    - Update .env with actual Supabase credentials
--
-- 4. Rollback:
--    - Keep backup of old views/policies before running
--    - Test in development branch first (use supabase___create_branch)
