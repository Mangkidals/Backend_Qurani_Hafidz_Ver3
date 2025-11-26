"""
Check if database has required columns for Mushaf layout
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

if not SUPABASE_URL or not SUPABASE_SERVICE_KEY:
    print("ERROR: Supabase credentials not found")
    exit(1)

headers = {
    "apikey": SUPABASE_SERVICE_KEY,
    "Authorization": f"Bearer {SUPABASE_SERVICE_KEY}",
    "Content-Type": "application/json"
}

async def check_columns():
    print("="*60)
    print("Checking Database Schema")
    print("="*60)
    print(f"Supabase: {SUPABASE_URL}\n")
    
    async with httpx.AsyncClient(timeout=10.0) as client:
        # Try to select columns
        response = await client.get(
            f"{SUPABASE_URL}/rest/v1/words",
            params={
                "select": "id,surah,ayah,page_number,line_number,position_in_line",
                "limit": "1"
            },
            headers=headers
        )
        
        if response.status_code == 200:
            print("[OK] All required columns exist!")
            print("  - page_number")
            print("  - line_number")
            print("  - position_in_line")
            print()
            
            data = response.json()
            if data and len(data) > 0:
                row = data[0]
                if row.get('page_number') is not None:
                    print(f"[INFO] Found data with page_number: {row['page_number']}")
                    print("[OK] Database already has page data!")
                else:
                    print("[INFO] Columns exist but no page data yet")
                    print("[ACTION] Run: python populate_page_data.py")
            else:
                print("[INFO] Table is empty or columns have no data")
                print("[ACTION] Run: python populate_page_data.py")
            
            return True
            
        elif response.status_code == 406 or "column" in response.text.lower():
            print("[ERROR] Required columns NOT found!")
            print()
            print("Missing columns:")
            print("  - page_number")
            print("  - line_number") 
            print("  - position_in_line")
            print()
            print("="*60)
            print("ACTION REQUIRED: Run Migration")
            print("="*60)
            print()
            print("Open Supabase SQL Editor and run this:")
            print()
            print("1. Go to: https://supabase.com/dashboard/project/xqguweftjklmzmrwtqet/sql")
            print("2. Click 'New Query'")
            print("3. Copy-paste this:")
            print()
            print("-" * 60)
            print("""
ALTER TABLE words ADD COLUMN IF NOT EXISTS page_number INT;
ALTER TABLE words ADD COLUMN IF NOT EXISTS line_number INT;
ALTER TABLE words ADD COLUMN IF NOT EXISTS position_in_line INT;

CREATE INDEX IF NOT EXISTS idx_words_page_line 
ON words(page_number, line_number, position_in_line) 
WHERE page_number IS NOT NULL;
            """.strip())
            print("-" * 60)
            print()
            print("4. Click 'Run' (or press Ctrl+Enter)")
            print("5. Wait for success message")
            print("6. Then run: python populate_page_data.py")
            print()
            
            return False
        else:
            print(f"[ERROR] Unexpected response: {response.status_code}")
            print(response.text[:200])
            return False

if __name__ == "__main__":
    result = asyncio.run(check_columns())
    
    if result:
        print("\n[OK] Database ready!")
        print("Next: python populate_page_data.py")
    else:
        print("\n[!] Database needs migration first")
