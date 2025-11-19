  -- =====================================================
  -- Supabase RLS (Row Level Security) Configuration
  -- For Qurani Hafidz Application
  -- =====================================================
  -- 
  -- CARA PAKAI:
  -- 1. Buka Supabase Dashboard: https://supabase.com/dashboard
  -- 2. Pilih project: xqguweftjklmzmrwtqet
  -- 3. Masuk ke SQL Editor
  -- 4. Copy paste script ini
  -- 5. Klik RUN
  -- 
  -- =====================================================

  -- =====================================================
  -- 1. TABEL AL-QURAN DATA (PUBLIC READ ACCESS)
  -- =====================================================
  -- Tabel ini berisi data Al-Quran yang bersifat read-only
  -- Semua user (authenticated & anonymous) bisa membaca
  -- =====================================================

  -- Enable RLS
  ALTER TABLE public.surat ENABLE ROW LEVEL SECURITY;
  ALTER TABLE public.quran_ayat ENABLE ROW LEVEL SECURITY;
  ALTER TABLE public.chapters ENABLE ROW LEVEL SECURITY;
  ALTER TABLE public.words ENABLE ROW LEVEL SECURITY;
  ALTER TABLE public.pages ENABLE ROW LEVEL SECURITY;
  ALTER TABLE public.info ENABLE ROW LEVEL SECURITY;
  ALTER TABLE public.m10_quran_ayah ENABLE ROW LEVEL SECURITY;
  ALTER TABLE public.audioayat ENABLE ROW LEVEL SECURITY;
  ALTER TABLE public.audiofull ENABLE ROW LEVEL SECURITY;

  -- Drop existing policies if any (untuk clean start)
  DROP POLICY IF EXISTS "Allow public read access to surat" ON public.surat;
  DROP POLICY IF EXISTS "Allow public read access to quran_ayat" ON public.quran_ayat;
  DROP POLICY IF EXISTS "Allow public read access to chapters" ON public.chapters;
  DROP POLICY IF EXISTS "Allow public read access to words" ON public.words;
  DROP POLICY IF EXISTS "Allow public read access to pages" ON public.pages;
  DROP POLICY IF EXISTS "Allow public read access to info" ON public.info;
  DROP POLICY IF EXISTS "Allow public read access to m10_quran_ayah" ON public.m10_quran_ayah;
  DROP POLICY IF EXISTS "Allow public read access to audioayat" ON public.audioayat;
  DROP POLICY IF EXISTS "Allow public read access to audiofull" ON public.audiofull;

  -- Create PUBLIC READ policies (anon + authenticated)
  CREATE POLICY "Allow public read access to surat"
  ON public.surat FOR SELECT
  TO anon, authenticated
  USING (true);

  CREATE POLICY "Allow public read access to quran_ayat"
  ON public.quran_ayat FOR SELECT
  TO anon, authenticated
  USING (true);

  CREATE POLICY "Allow public read access to chapters"
  ON public.chapters FOR SELECT
  TO anon, authenticated
  USING (true);

  CREATE POLICY "Allow public read access to words"
  ON public.words FOR SELECT
  TO anon, authenticated
  USING (true);

  CREATE POLICY "Allow public read access to pages"
  ON public.pages FOR SELECT
  TO anon, authenticated
  USING (true);

  CREATE POLICY "Allow public read access to info"
  ON public.info FOR SELECT
  TO anon, authenticated
  USING (true);

  CREATE POLICY "Allow public read access to m10_quran_ayah"
  ON public.m10_quran_ayah FOR SELECT
  TO anon, authenticated
  USING (true);

  CREATE POLICY "Allow public read access to audioayat"
  ON public.audioayat FOR SELECT
  TO anon, authenticated
  USING (true);

  CREATE POLICY "Allow public read access to audiofull"
  ON public.audiofull FOR SELECT
  TO anon, authenticated
  USING (true);

  -- =====================================================
  -- 2. USER PROFILES (PRIVATE - AUTHENTICATED ONLY)
  -- =====================================================
  -- User hanya bisa akses data profile mereka sendiri
  -- =====================================================

  ALTER TABLE public.user_profiles ENABLE ROW LEVEL SECURITY;

  DROP POLICY IF EXISTS "Users can view own profile" ON public.user_profiles;
  DROP POLICY IF EXISTS "Users can update own profile" ON public.user_profiles;
  DROP POLICY IF EXISTS "Users can insert own profile" ON public.user_profiles;

  -- Read: User hanya bisa baca profile sendiri
  CREATE POLICY "Users can view own profile"
  ON public.user_profiles FOR SELECT
  TO authenticated
  USING (auth.uid() = id);

  -- Update: User hanya bisa update profile sendiri
  CREATE POLICY "Users can update own profile"
  ON public.user_profiles FOR UPDATE
  TO authenticated
  USING (auth.uid() = id)
  WITH CHECK (auth.uid() = id);

  -- Insert: User bisa create profile untuk diri sendiri (saat sign up)
  CREATE POLICY "Users can insert own profile"
  ON public.user_profiles FOR INSERT
  TO authenticated
  WITH CHECK (auth.uid() = id);

  -- =====================================================
  -- 3. USER PROGRESS (PRIVATE - AUTHENTICATED ONLY)
  -- =====================================================
  -- User hanya bisa akses progress mereka sendiri
  -- =====================================================

  ALTER TABLE public.user_progress ENABLE ROW LEVEL SECURITY;

  DROP POLICY IF EXISTS "Users can view own progress" ON public.user_progress;
  DROP POLICY IF EXISTS "Users can insert own progress" ON public.user_progress;
  DROP POLICY IF EXISTS "Users can update own progress" ON public.user_progress;

  -- Read: User hanya bisa baca progress sendiri
  CREATE POLICY "Users can view own progress"
  ON public.user_progress FOR SELECT
  TO authenticated
  USING (auth.uid() = user_id);

  -- Insert: User bisa create progress untuk diri sendiri
  CREATE POLICY "Users can insert own progress"
  ON public.user_progress FOR INSERT
  TO authenticated
  WITH CHECK (auth.uid() = user_id);

  -- Update: User bisa update progress sendiri
  CREATE POLICY "Users can update own progress"
  ON public.user_progress FOR UPDATE
  TO authenticated
  USING (auth.uid() = user_id)
  WITH CHECK (auth.uid() = user_id);

  -- =====================================================
  -- 4. LIVE SESSIONS (MIXED ACCESS)
  -- =====================================================
  -- Anonymous users: Bisa create session (untuk testing/trial)
  -- Authenticated users: Bisa CRUD session mereka sendiri
  -- =====================================================

  ALTER TABLE public.live_sessions ENABLE ROW LEVEL SECURITY;

  DROP POLICY IF EXISTS "Anyone can create session" ON public.live_sessions;
  DROP POLICY IF EXISTS "Authenticated users can view own sessions" ON public.live_sessions;
  DROP POLICY IF EXISTS "Authenticated users can update own sessions" ON public.live_sessions;
  DROP POLICY IF EXISTS "Service role can do anything" ON public.live_sessions;

  -- Insert: Semua orang bisa create session (termasuk anonymous)
  CREATE POLICY "Anyone can create session"
  ON public.live_sessions FOR INSERT
  TO anon, authenticated
  WITH CHECK (true);

  -- Read: Authenticated user hanya bisa baca session sendiri
  -- Anonymous user tidak bisa read (karena tidak ada user_uuid)
  CREATE POLICY "Authenticated users can view own sessions"
  ON public.live_sessions FOR SELECT
  TO authenticated
  USING (
    auth.uid() = user_uuid OR 
    user_uuid IS NULL  -- Allow viewing anonymous sessions
  );

  -- Update: Authenticated user hanya bisa update session sendiri
  CREATE POLICY "Authenticated users can update own sessions"
  ON public.live_sessions FOR UPDATE
  TO authenticated
  USING (auth.uid() = user_uuid)
  WITH CHECK (auth.uid() = user_uuid);

  -- Service role bypass (untuk backend)
  -- Note: Service role key automatically bypasses RLS
  -- This policy is just for documentation purposes

  -- =====================================================
  -- 5. TRANSCRIPT LOGS (LINKED TO SESSIONS)
  -- =====================================================
  -- Transcript mengikuti session_id
  -- =====================================================

  ALTER TABLE public.transcript_logs ENABLE ROW LEVEL SECURITY;

  DROP POLICY IF EXISTS "Anyone can insert transcript" ON public.transcript_logs;
  DROP POLICY IF EXISTS "Users can view transcripts of own sessions" ON public.transcript_logs;

  -- Insert: Semua orang bisa create transcript (backend handle)
  CREATE POLICY "Anyone can insert transcript"
  ON public.transcript_logs FOR INSERT
  TO anon, authenticated
  WITH CHECK (true);

  -- Read: User bisa baca transcript dari session mereka
  CREATE POLICY "Users can view transcripts of own sessions"
  ON public.transcript_logs FOR SELECT
  TO authenticated
  USING (
    EXISTS (
      SELECT 1 FROM public.live_sessions 
      WHERE live_sessions.session_id = transcript_logs.session_id 
      AND live_sessions.user_uuid = auth.uid()
    )
  );

  -- =====================================================
  -- 6. DATABASE TRIGGERS (AUTO-CREATE USER PROFILE)
  -- =====================================================
  -- Otomatis create user_profiles saat user signup
  -- =====================================================

  -- Drop existing trigger and function if any
  DROP TRIGGER IF EXISTS on_auth_user_created ON auth.users;
  DROP FUNCTION IF EXISTS public.handle_new_user();

  -- Create function to handle new user signup
  CREATE OR REPLACE FUNCTION public.handle_new_user()
  RETURNS TRIGGER
  SECURITY DEFINER
  SET search_path = public
  LANGUAGE plpgsql
  AS $$
  BEGIN
    -- Create user profile automatically
    INSERT INTO public.user_profiles (
      id,
      email,
      full_name,
      created_at,
      updated_at
    )
    VALUES (
      NEW.id,
      NEW.email,
      COALESCE(NEW.raw_user_meta_data->>'full_name', NEW.email),
      NOW(),
      NOW()
    );
    
    RETURN NEW;
  END;
  $$;

  -- Create trigger to execute function on user signup
  CREATE TRIGGER on_auth_user_created
    AFTER INSERT ON auth.users
    FOR EACH ROW
    EXECUTE FUNCTION public.handle_new_user();

  COMMENT ON FUNCTION public.handle_new_user() IS 'Automatically creates user profile when new user signs up';

  -- =====================================================
  -- SUMMARY & TESTING
  -- =====================================================

  -- Check policies
  SELECT 
    schemaname,
    tablename,
    policyname,
    permissive,
    roles,
    cmd,
    qual,
    with_check
  FROM pg_policies
  WHERE schemaname = 'public'
  ORDER BY tablename, policyname;

  -- =====================================================
  -- TEST QUERIES (Run from SQL Editor)
  -- =====================================================

  -- Test 1: Anonymous user bisa baca data Quran
  -- SELECT * FROM public.surat LIMIT 5;
  -- SELECT * FROM public.quran_ayat WHERE surah_id = 1 LIMIT 5;

  -- Test 2: Anonymous user bisa create session
  -- INSERT INTO public.live_sessions (session_id, user_id, surah_id, ayah, position, mode, status)
  -- VALUES ('test-session-' || gen_random_uuid(), 'anonymous', 1, 1, 0, 'surah', 'active')
  -- RETURNING *;

  -- Test 3: Authenticated user bisa baca profile sendiri
  -- (Harus login dulu via Auth > Users)
  -- SELECT * FROM public.user_profiles WHERE id = auth.uid();

  -- Test 4: Authenticated user bisa baca progress sendiri
  -- SELECT * FROM public.user_progress WHERE user_id = auth.uid();

  -- =====================================================
  -- IMPORTANT NOTES
  -- =====================================================
  -- 
  -- 1. Backend menggunakan SERVICE_ROLE_KEY yang bypass semua RLS
  --    Backend bebas melakukan CRUD tanpa batasan
  -- 
  -- 2. Flutter app menggunakan ANON_KEY untuk:
  --    - Anonymous users: bisa baca Quran data + create session
  --    - Authenticated users: bisa CRUD data mereka sendiri
  -- 
  -- 3. User data (profiles, progress, sessions) PROTECTED
  --    Hanya bisa diakses oleh pemilik data
  -- 
  -- 4. Quran data (surat, ayat, words, audio) PUBLIC READ-ONLY
  --    Semua user bisa baca, tidak ada yang bisa write (kecuali service role)
  -- 
  -- =====================================================
