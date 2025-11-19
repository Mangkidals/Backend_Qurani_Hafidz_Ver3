# 🔐 Setup Supabase RLS (Row Level Security)

## 📋 Overview

Script ini mengatur **Row Level Security** di Supabase untuk mengontrol akses ke database. Setelah RLS diaktifkan, aplikasi frontend akan bisa mengakses data dengan aman.

---

## 🚨 Masalah Yang Diperbaiki

### **Sebelum RLS:**
❌ **Anonymous users tidak bisa baca data Quran** (tables error)  
❌ **App selalu gagal load data dari Supabase**  
❌ **Backend bisa simpan data, tapi frontend tidak bisa read**

### **Setelah RLS:**
✅ **Anonymous users bisa baca data Quran** (surat, ayat, audio)  
✅ **Anonymous users bisa create recitation session**  
✅ **Authenticated users bisa CRUD data mereka sendiri** (profiles, progress)  
✅ **Backend tetap bisa simpan semua data** (menggunakan service role key)

---

## 📊 Tabel & Access Control

| Tabel | Anonymous (anon) | Authenticated | Backend (service_role) |
|-------|------------------|---------------|------------------------|
| **📖 Data Quran** | | | |
| `surat` | ✅ Read | ✅ Read | ✅ Full Access |
| `quran_ayat` | ✅ Read | ✅ Read | ✅ Full Access |
| `chapters` | ✅ Read | ✅ Read | ✅ Full Access |
| `words` | ✅ Read | ✅ Read | ✅ Full Access |
| `pages` | ✅ Read | ✅ Read | ✅ Full Access |
| `m10_quran_ayah` | ✅ Read | ✅ Read | ✅ Full Access |
| `audioayat` | ✅ Read | ✅ Read | ✅ Full Access |
| `audiofull` | ✅ Read | ✅ Read | ✅ Full Access |
| **👤 User Data** | | | |
| `user_profiles` | ❌ No Access | ✅ Own Data Only | ✅ Full Access |
| `user_progress` | ❌ No Access | ✅ Own Data Only | ✅ Full Access |
| **📝 Sessions** | | | |
| `live_sessions` | ✅ Insert Only | ✅ Own Data (CRUD) | ✅ Full Access |
| `transcript_logs` | ✅ Insert Only | ✅ Own Transcripts | ✅ Full Access |

---

## 🎯 Cara Menggunakan

### **Step 1: Buka Supabase Dashboard**

1. Buka browser dan pergi ke: **https://supabase.com/dashboard**
2. Login dengan akun Anda
3. Pilih project: **`xqguweftjklmzmrwtqet`**

### **Step 2: Masuk ke SQL Editor**

1. Di sidebar kiri, klik **"SQL Editor"**
2. Klik **"New query"** (tombol hijau)

### **Step 3: Copy & Paste SQL Script**

1. Buka file: `setup_rls_policies.sql`
2. **Copy SEMUA isi file** (Ctrl+A, Ctrl+C)
3. **Paste ke SQL Editor** di Supabase (Ctrl+V)

### **Step 4: Run Script**

1. Klik tombol **"RUN"** (pojok kanan bawah)
2. Tunggu hingga selesai (sekitar 5-10 detik)
3. Jika sukses, akan muncul pesan **"Success"** dan hasil query

### **Step 5: Verifikasi Policies**

Script akan otomatis menampilkan daftar policies yang terpasang. Cek output query untuk memastikan:

- ✅ Semua tabel data Quran punya policy `Allow public read access`
- ✅ Tabel user data punya policy `Users can view/update/insert own`
- ✅ Live sessions punya policy `Anyone can create session`

---

## 🧪 Testing Access

### **Test 1: Anonymous User Baca Data Quran**

Di SQL Editor, jalankan query ini (tanpa login):

```sql
-- Test baca data surat
SELECT * FROM public.surat LIMIT 5;

-- Test baca data ayat
SELECT * FROM public.quran_ayat WHERE surah_id = 1 LIMIT 5;

-- Test baca data chapters
SELECT * FROM public.chapters LIMIT 5;
```

**Expected Result:** ✅ Data muncul tanpa error

---

### **Test 2: Anonymous User Create Session**

```sql
-- Test create session sebagai anonymous user
INSERT INTO public.live_sessions (
  session_id, 
  user_id, 
  surah_id, 
  ayah, 
  position, 
  mode, 
  status
)
VALUES (
  'test-' || gen_random_uuid()::text, 
  'anonymous', 
  1, 
  1, 
  0, 
  'surah', 
  'active'
)
RETURNING *;
```

**Expected Result:** ✅ Session berhasil dibuat

---

### **Test 3: Authenticated User Access**

Untuk test ini, Anda perlu:

1. **Create test user** via **Auth > Users** di dashboard
2. **Login sebagai user tersebut** di Flutter app
3. Jalankan query ini di SQL Editor:

```sql
-- Check user ID yang sedang login
SELECT auth.uid();

-- Test baca profile sendiri
SELECT * FROM public.user_profiles WHERE id = auth.uid();

-- Test baca progress sendiri
SELECT * FROM public.user_progress WHERE user_id = auth.uid();
```

**Expected Result:** ✅ Hanya data user yang sedang login yang muncul

---

### **Test 4: Anonymous User TIDAK Bisa Baca User Data**

```sql
-- Test baca user profiles (harus gagal)
SELECT * FROM public.user_profiles LIMIT 1;

-- Test baca user progress (harus gagal)
SELECT * FROM public.user_progress LIMIT 1;
```

**Expected Result:** ❌ Error atau data kosong (karena RLS block)

---

## 🔍 Troubleshooting

### **Problem 1: "permission denied for table X"**

**Penyebab:** RLS policy belum diatur untuk anonymous users

**Solusi:**
1. Pastikan script sudah dijalankan dengan benar
2. Cek apakah policy sudah ada:
```sql
SELECT * FROM pg_policies WHERE tablename = 'nama_tabel';
```
3. Jika belum ada, run ulang script `setup_rls_policies.sql`

---

### **Problem 2: "new row violates row-level security policy"**

**Penyebab:** User mencoba insert/update data yang tidak sesuai policy

**Solusi:**
- Untuk **authenticated users**: Pastikan `user_id` atau `user_uuid` sesuai dengan `auth.uid()`
- Untuk **anonymous users**: Pastikan hanya insert ke tabel yang diizinkan (live_sessions, transcript_logs)

---

### **Problem 3: Backend Tidak Bisa Simpan Data**

**Penyebab:** Backend menggunakan anon key (salah!)

**Solusi:**
1. Cek file `.env` di backend
2. Pastikan menggunakan **`SUPABASE_SERVICE_KEY`** (bukan anon key)
3. Service role key bypass semua RLS

```env
# ✅ BENAR
SUPABASE_SERVICE_KEY=eyJhbGciOiJIUzI1NiIsInR5cCI6IkpXVCJ9...service_role...

# ❌ SALAH
SUPABASE_ANON_KEY=eyJhbGciOiJIUzI1NiIsInR5cCI6IkpXVCJ9...anon...
```

---

### **Problem 4: Flutter App Masih Error Setelah Setup RLS**

**Penyebab:** App masih pakai cache lama atau koneksi Supabase belum refresh

**Solusi:**
1. **Restart Flutter app** (stop & run ulang)
2. **Clear app cache**:
```bash
flutter clean
flutter pub get
flutter run
```
3. **Cek AppConfig** di `lib/config/app_config.dart`:
```dart
static const String supabaseUrl = 'https://xqguweftjklmzmrwtqet.supabase.co';
static const String supabaseAnonKey = 'eyJhbGci...anon...'; // Harus anon key!
```

---

## 📝 Notes Penting

### **1. Backend vs Frontend Keys**

| Component | Key Type | Purpose |
|-----------|----------|---------|
| **Backend (Python)** | `SUPABASE_SERVICE_KEY` | Bypass RLS, full access |
| **Frontend (Flutter)** | `SUPABASE_ANON_KEY` | Restricted by RLS policies |

### **2. Anonymous vs Authenticated**

- **Anonymous users** = Users yang belum login
  - Bisa: Baca data Quran, create session
  - Tidak bisa: Baca/update user data, view history
  
- **Authenticated users** = Users yang sudah login
  - Bisa: Semua yang anonymous bisa + CRUD data sendiri
  - Tidak bisa: Akses data user lain

### **3. Security Best Practices**

✅ **DO:**
- Gunakan service role key **HANYA** di backend (server-side)
- Gunakan anon key di frontend (client-side)
- Enable RLS di semua tabel yang berisi user data
- Test policies dengan user yang berbeda

❌ **DON'T:**
- Jangan simpan service role key di frontend
- Jangan disable RLS di production
- Jangan pakai `USING (true)` untuk user data

---

## 🎉 Setelah Setup Berhasil

Aplikasi Anda sekarang:

✅ **Anonymous users bisa:**
- Browse daftar surah
- Baca ayat Al-Quran
- Mulai recitation session (trial mode)
- Dengar audio bacaan

✅ **Authenticated users bisa:**
- Semua yang anonymous bisa
- Simpan progress hafalan
- Lihat history recitation
- Tracking performa (accuracy, tartib)
- Sync data antar device

✅ **Backend bisa:**
- Simpan semua session data
- Update user progress
- Log transcripts
- Full database access

---

## 🔗 Resources

- **Supabase Dashboard**: https://supabase.com/dashboard
- **RLS Documentation**: https://supabase.com/docs/guides/auth/row-level-security
- **Your Project URL**: https://xqguweftjklmzmrwtqet.supabase.co

---

## 📞 Support

Jika ada masalah setelah setup:

1. **Check logs** di Supabase Dashboard > Logs
2. **Verify policies** dengan query:
```sql
SELECT * FROM pg_policies WHERE schemaname = 'public';
```
3. **Test dengan SQL Editor** untuk isolate masalah

---

**Setup Date:** 2025-01-11  
**Database:** xqguweftjklmzmrwtqet.supabase.co  
**Status:** ✅ Ready to Deploy
