# 🕌 Backend Cuda Qurani

Backend server untuk aplikasi **Qurani** - aplikasi hafalan Al-Quran dengan fitur Speech-to-Text (STT) real-time menggunakan Whisper AI.

---

## 📁 Struktur Proyek

```
backend_cuda_qurani/
│
├── 📂 app/                          # 🎯 FOLDER UTAMA APLIKASI
│   │
│   ├── 📂 api/                      # API Endpoints (REST)
│   │   ├── __init__.py
│   │   ├── results_routes.py        # Endpoint untuk hasil bacaan/rekaman
│   │   └── session_routes.py        # Endpoint untuk manajemen sesi
│   │
│   ├── 📂 audio/                    # Pemrosesan Audio
│   │   ├── __init__.py
│   │   ├── enhancer.py              # Audio enhancement/peningkatan kualitas
│   │   ├── noise_classifier.py      # Klasifikasi noise/bising
│   │   ├── quality_analyzer.py      # Analisis kualitas audio
│   │   └── stream_monitor.py        # Monitor streaming audio real-time
│   │
│   ├── 📂 core/                     # Core/Inti Sistem
│   │   ├── __init__.py
│   │   ├── quran_preloader.py       # Preload data Quran ke cache
│   │   ├── quran_preloader_fixed.py # Versi fixed dari preloader
│   │   ├── redis_session_manager.py # Manajemen sesi dengan Redis
│   │   └── status_helper.py         # Helper untuk status tracking
│   │
│   ├── 📂 routers/                  # FastAPI Routers
│   │   ├── __init__.py
│   │   ├── health_router.py         # Health check endpoints
│   │   ├── recite_router.py         # 🎤 Router utama untuk recitation/STT
│   │   ├── session_router.py        # Router manajemen sesi
│   │   └── websocket_router.py      # WebSocket untuk streaming real-time
│   │
│   ├── 📂 services/                 # Business Logic Services
│   │   ├── __init__.py
│   │   ├── constants.py             # Konstanta aplikasi
│   │   ├── recitation_service.py    # Service untuk proses recitation
│   │   ├── session_service.py       # Service untuk sesi pengguna
│   │   └── time_tracker.py          # Pelacak waktu membaca
│   │
│   ├── 📂 tajweed/                  # Analisis Tajweed
│   │   ├── __init__.py
│   │   ├── analyzer.py              # Analyzer tajweed utama
│   │   ├── makharij_analyzer.py     # Analisis makharijul huruf
│   │   └── rules_config.json        # Konfigurasi aturan tajweed
│   │
│   ├── 📂 utils/                    # Utilities
│   │   ├── __init__.py
│   │   └── results_helper.py        # Helper untuk format hasil
│   │
│   ├── 📂 whisper-base-ar-quran/    # 🤖 Model Whisper untuk Quran Arabic
│   │
│   │── 📄 main_modular.py           # ⭐ Entry point utama (modular)
│   ├── 📄 main_new.py               # Entry point alternatif
│   │
│   ├── 📄 whisper_service.py        # 🎙️ Service Whisper STT (CORE!)
│   ├── 📄 vad_service.py            # Voice Activity Detection
│   ├── 📄 text_alignment.py         # Pencocokan teks hasil STT
│   ├── 📄 word_processor.py         # Pemrosesan kata per kata
│   │
│   ├── 📄 supabase_client.py        # Client untuk Supabase DB
│   ├── 📄 redis_client.py           # Client untuk Redis Cache
│   │
│   ├── 📄 api_models.py             # Pydantic models untuk API
│   ├── 📄 swagger_docs.py           # Dokumentasi Swagger/OpenAPI
│   ├── 📄 jwt_validator.py          # Validasi JWT token
│   │
│   ├── 📄 location_parser.py        # Parser lokasi ayat (surah, ayah, word)
│   ├── 📄 page_location_helper.py   # Helper untuk navigasi halaman mushaf
│   ├── 📄 juz_location_helper.py    # Helper untuk navigasi juz
│   ├── 📄 page_tracker.py           # Pelacak halaman
│   ├── 📄 setoran_helper.py         # Helper untuk setoran hafalan
│   ├── 📄 duration_tracker.py       # Pelacak durasi membaca
│   └── 📄 websocket_mushaf.py       # WebSocket khusus view mushaf
│
├── 📂 migrations/                   # Database migrations
│
├── 📄 .env                          # Environment variables (RAHASIA!)
├── 📄 .env.example                  # Template environment
├── 📄 .env.ubuntu                   # Env untuk server Ubuntu
│
├── 📄 requirements.txt              # Dependencies utama
├── 📄 requirements-cpu.txt          # Dependencies untuk CPU only
├── 📄 requirements-minimal.txt      # Dependencies minimal
├── 📄 requirements-audio.txt        # Dependencies audio processing
│
├── 📄 setup_rls_policies.sql        # SQL untuk Row Level Security
├── 📄 MIGRATION_SQL_SIMPLE.sql      # SQL migration sederhana
├── 📄 supabase_schema.sql           # Schema database Supabase
│
├── 📄 Cuda_Qurani_Backend_Colab.ipynb  # Notebook untuk Google Colab
└── 📄 IMPLEMENTATION_SUMMARY.md     # Ringkasan implementasi
```

---

## 🏗️ Arsitektur Sistem

```
┌─────────────────────────────────────────────────────────────────┐
│                      Flutter App (Frontend)                      │
└──────────────────────────────┬──────────────────────────────────┘
                               │
                    HTTP/WebSocket Requests
                               │
                               ▼
┌─────────────────────────────────────────────────────────────────┐
│                    FastAPI Server (Backend)                      │
│  ┌─────────────┐  ┌─────────────┐  ┌─────────────────────────┐  │
│  │   Routers   │  │  Services   │  │     Core Components     │  │
│  │  - recite   │──│ - recitation│──│ - whisper_service       │  │
│  │  - session  │  │ - session   │  │ - text_alignment        │  │
│  │  - health   │  │ - time      │  │ - word_processor        │  │
│  │  - websocket│  │             │  │ - vad_service           │  │
│  └─────────────┘  └─────────────┘  └─────────────────────────┘  │
│                                                                  │
│  ┌─────────────────────────────────────────────────────────────┐│
│  │                    Audio Processing                          ││
│  │  enhancer → noise_classifier → quality_analyzer → stream    ││
│  └─────────────────────────────────────────────────────────────┘│
│                                                                  │
│  ┌─────────────────────────────────────────────────────────────┐│
│  │                    Tajweed Analysis                          ││
│  │  analyzer.py ← makharij_analyzer.py ← rules_config.json     ││
│  └─────────────────────────────────────────────────────────────┘│
└───────────────────────────┬──────────────────────────────────────┘
                            │
            ┌───────────────┼───────────────┐
            │               │               │
            ▼               ▼               ▼
    ┌─────────────┐ ┌─────────────┐ ┌─────────────┐
    │   Redis     │ │  Supabase   │ │   Whisper   │
    │   Cache     │ │  Database   │ │   Model     │
    │             │ │             │ │  (AI/ML)    │
    └─────────────┘ └─────────────┘ └─────────────┘
```

---

## 🔧 Penjelasan Komponen Utama

### 1. 📂 `routers/` - API Endpoints

| File | Fungsi |
|------|--------|
| `recite_router.py` | **Router terbesar** - Menangani semua endpoint recitation/STT, mulai dari start session, process audio, hingga get results |
| `session_router.py` | Manajemen sesi pengguna (create, update, delete session) |
| `health_router.py` | Health check untuk monitoring server (`/health`, `/ready`) |
| `websocket_router.py` | WebSocket untuk streaming audio real-time dari app ke server |

### 2. 📂 `services/` - Business Logic

| File | Fungsi |
|------|--------|
| `recitation_service.py` | Logic utama untuk proses recitation - menghubungkan audio → Whisper → text alignment |
| `session_service.py` | Logic untuk manajemen sesi hafalan pengguna |
| `time_tracker.py` | Melacak durasi waktu membaca per ayat/surah |
| `constants.py` | Konstanta seperti threshold accuracy, maksimum retry, dll |

### 3. 📂 `core/` - Komponen Inti

| File | Fungsi |
|------|--------|
| `quran_preloader.py` | Preload seluruh data Quran (114 surah, 6236 ayat) ke Redis cache saat server startup |
| `redis_session_manager.py` | Menyimpan state sesi pengguna di Redis (posisi ayat, progress, word status) |
| `status_helper.py` | Helper untuk update status bacaan (CORRECT, INCORRECT, SKIP, dll) |

### 4. 📂 `audio/` - Audio Processing

| File | Fungsi |
|------|--------|
| `enhancer.py` | Meningkatkan kualitas audio (noise reduction, normalization) |
| `noise_classifier.py` | Klasifikasi jenis noise (background, wind, static) |
| `quality_analyzer.py` | Analisis SNR, clarity, volume level audio |
| `stream_monitor.py` | Monitor real-time audio stream untuk deteksi silence/speech |

### 5. 📂 `tajweed/` - Analisis Tajweed

| File | Fungsi |
|------|--------|
| `analyzer.py` | Analisis aturan tajweed (Ghunnah, Qalqalah, Mad, Idgham, dll) |
| `makharij_analyzer.py` | Analisis makharijul huruf (tempat keluarnya huruf) |
| `rules_config.json` | Konfigurasi semua aturan tajweed dalam JSON |

---

## 📄 File-file Penting di Root `app/`

| File | Fungsi | Prioritas |
|------|--------|-----------|
| `whisper_service.py` | **Service utama STT** - Load model Whisper, transcribe audio → text | ⭐⭐⭐⭐⭐ |
| `text_alignment.py` | Mencocokkan hasil transcription dengan ayat Quran yang benar | ⭐⭐⭐⭐⭐ |
| `word_processor.py` | Proses kata per kata - compare, scoring, status update | ⭐⭐⭐⭐ |
| `vad_service.py` | Voice Activity Detection - deteksi kapan user mulai/berhenti bicara | ⭐⭐⭐⭐ |
| `supabase_client.py` | Client untuk koneksi ke Supabase (database utama) | ⭐⭐⭐ |
| `redis_client.py` | Client untuk koneksi ke Redis (cache & session) | ⭐⭐⭐ |
| `main_modular.py` | **Entry point** - FastAPI app initialization | ⭐⭐⭐⭐⭐ |
| `api_models.py` | Pydantic models untuk validasi request/response | ⭐⭐⭐ |

---

## 🔄 Flow Proses STT (Speech-to-Text)

```
1. 📱 User buka app, pilih surah & ayat
         │
         ▼
2. 🎤 User tekan tombol record, audio stream dimulai
         │
         ▼
3. 📡 Audio dikirim via WebSocket ke backend
         │
         ▼
4. 🔊 audio/ → Audio diproses (enhance, noise filter)
         │
         ▼
5. 🤖 whisper_service.py → Transcribe audio ke teks Arab
         │
         ▼
6. 📝 text_alignment.py → Cocokkan dengan ayat Quran
         │
         ▼
7. 📊 word_processor.py → Hitung score per kata
         │
         ▼
8. 📖 tajweed/analyzer.py → Analisis tajweed
         │
         ▼
9. 💾 Simpan hasil ke Redis (real-time) & Supabase (permanent)
         │
         ▼
10. 📱 Kirim hasil ke app via WebSocket
```

---

## 🗄️ Database Schema (Supabase)

### Tabel Utama:

| Tabel | Fungsi |
|-------|--------|
| `surahs` | Data 114 surah (id, name, total_ayahs) |
| `ayahs` | Data 6236 ayat (surah_id, ayah_number, text, text_uthmani) |
| `words` | Data kata per kata dalam ayat |
| `pages` | Data halaman mushaf |
| `users` | Data pengguna (dari Supabase Auth) |
| `reading_sessions` | Sesi membaca/hafalan pengguna |
| `session_statistics` | Statistik per sesi (accuracy, duration) |
| `achievements` | Pencapaian/badge pengguna |

---

## 🚀 Cara Menjalankan

### 1. Install Dependencies
```bash
pip install -r requirements.txt
```

### 2. Setup Environment
```bash
cp .env.example .env
# Edit .env dengan kredensial Supabase & Redis
```

### 3. Jalankan Server
```bash
# Development
uvicorn app.main_modular:app --reload --host 0.0.0.0 --port 8000

# Production
uvicorn app.main_modular:app --host 0.0.0.0 --port 8000 --workers 4
```

### 4. Atau via Google Colab
Buka `Cuda_Qurani_Backend_Colab.ipynb` untuk menjalankan dengan GPU gratis.

---

## 🔑 Environment Variables

| Variable | Deskripsi |
|----------|-----------|
| `SUPABASE_URL` | URL project Supabase |
| `SUPABASE_KEY` | Anon/Service key Supabase |
| `REDIS_URL` | URL Redis server |
| `WHISPER_MODEL` | Model Whisper yang digunakan (base, small, medium) |
| `API_SECRET_KEY` | Secret key untuk JWT |

---

## 📚 API Documentation

Setelah server berjalan, akses:
- **Swagger UI**: `http://localhost:8000/docs`
- **ReDoc**: `http://localhost:8000/redoc`

---

## 🛠️ Teknologi yang Digunakan

| Teknologi | Kegunaan |
|-----------|----------|
| **FastAPI** | Web framework Python (high-performance) |
| **Whisper** | Model AI untuk Speech-to-Text |
| **Redis** | In-memory cache & session storage |
| **Supabase** | PostgreSQL database + Auth |
| **WebSocket** | Real-time communication |
| **PyTorch** | Machine learning framework |

---

## 📝 Catatan Pengembangan

- Model Whisper bisa diganti di folder `whisper-base-ar-quran/`
- Tajweed rules bisa dikustomisasi di `tajweed/rules_config.json`
- Untuk CPU-only, gunakan `requirements-cpu.txt`

---

*Dibuat dengan ❤️ untuk membantu umat menghafal Al-Quran*
