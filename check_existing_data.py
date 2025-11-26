"""
Check existing data in pages and words tables
"""
import os
import asyncio
import httpx
from dotenv import load_dotenv
from pathlib import Path

SCRIPT_DIR = Path(__file__).parent
load_dotenv(SCRIPT_DIR / ".env")

SUPABASE_URL = os.getenv("SUPABASE_URL", "")
SUPABASE_SERVICE_KEY = os.getenv("SUPABASE_SERVICE_KEY", "")

headers = {
    "apikey": SUPABASE_SERVICE_KEY,
    "Authorization": f"Bearer {SUPABASE_SERVICE_KEY}",
    "Content-Type": "application/json"
}

async def check_data():
    print("="*60)
    print("Checking Existing Database Data")
    print("="*60)
    
    async with httpx.AsyncClient(timeout=10.0) as client:
        # Check pages table
        print("\n[1] Checking 'pages' table...")
        response = await client.get(
            f"{SUPABASE_URL}/rest/v1/pages",
            params={"select": "page_number,line_number,first_word_id,last_word_id,surah_number", "limit": "5"},
            headers=headers
        )
        
        if response.status_code == 200:
            pages = response.json()
            print(f"[OK] Found {len(pages)} rows (showing first 5)")
            if pages:
                for p in pages[:3]:
                    print(f"  Page {p.get('page_number')}, Line {p.get('line_number')}, Words: {p.get('first_word_id')}-{p.get('last_word_id')}")
                
                # Count total pages
                count_resp = await client.get(
                    f"{SUPABASE_URL}/rest/v1/pages",
                    params={"select": "page_number"},
                    headers=headers
                )
                if count_resp.status_code == 200:
                    total_pages = len(set(p['page_number'] for p in count_resp.json() if p.get('page_number')))
                    print(f"\n[INFO] Total unique pages: {total_pages}")
            else:
                print("[WARN] Pages table is empty!")
        else:
            print(f"[ERROR] Failed to query pages: {response.status_code}")
        
        # Check words table
        print("\n[2] Checking 'words' table...")
        response = await client.get(
            f"{SUPABASE_URL}/rest/v1/words",
            params={"select": "id,surah,ayah,word,text,location", "limit": "5"},
            headers=headers
        )
        
        if response.status_code == 200:
            words = response.json()
            print(f"[OK] Found {len(words)} rows (showing first 5)")
            if words:
                for w in words[:3]:
                    print(f"  ID: {w.get('id')}, Surah {w.get('surah')}:{w.get('ayah')}, Word: {w.get('word')}, Text: {w.get('text', '')[:20]}")
                
                # Check if words has page columns
                sample_word = words[0]
                has_page = 'page_number' in sample_word
                has_line = 'line_number' in sample_word
                
                if has_page and has_line:
                    print("\n[OK] Words table already has page_number and line_number!")
                else:
                    print("\n[INFO] Words table does NOT have page columns yet")
                    print("[ACTION] Need to populate from pages table")
            else:
                print("[WARN] Words table is empty!")
        else:
            print(f"[ERROR] Failed to query words: {response.status_code}")
        
        # Check m10_quran_ayah
        print("\n[3] Checking 'm10_quran_ayah' table...")
        response = await client.get(
            f"{SUPABASE_URL}/rest/v1/m10_quran_ayah",
            params={"select": "surah_id,ayah,page,line_start,line_end", "limit": "3"},
            headers=headers
        )
        
        if response.status_code == 200:
            ayahs = response.json()
            print(f"[OK] Found {len(ayahs)} rows")
            if ayahs:
                for a in ayahs:
                    print(f"  Surah {a.get('surah_id')}:{a.get('ayah')}, Page {a.get('page')}, Lines {a.get('line_start')}-{a.get('line_end')}")
        else:
            print(f"[ERROR] Failed to query m10_quran_ayah: {response.status_code}")
        
        print("\n" + "="*60)
        print("Summary")
        print("="*60)
        print("\nData sources available:")
        print("  1. pages table - with page_number, line_number, word ranges")
        print("  2. m10_quran_ayah - with page, line_start, line_end per ayah")
        print("  3. words table - needs to be linked to pages")
        print()

if __name__ == "__main__":
    asyncio.run(check_data())
