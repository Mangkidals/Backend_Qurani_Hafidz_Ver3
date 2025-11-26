"""
Script to Populate Mushaf Page Data from Quran.com API
This will add page_number, line_number, position_in_line to your words table
"""

import asyncio
import os
import httpx
from dotenv import load_dotenv

# Load environment variables
load_dotenv()

SUPABASE_URL = os.getenv("SUPABASE_URL", "")
SUPABASE_SERVICE_KEY = os.getenv("SUPABASE_SERVICE_KEY", "")

if not SUPABASE_URL or not SUPABASE_SERVICE_KEY:
    print("ERROR: Please set SUPABASE_URL and SUPABASE_SERVICE_KEY in .env file")
    exit(1)

headers = {
    "apikey": SUPABASE_SERVICE_KEY,
    "Authorization": f"Bearer {SUPABASE_SERVICE_KEY}",
    "Content-Type": "application/json"
}


async def fetch_page_from_quran_com(page_number: int):
    """
    Fetch page data from Quran.com API
    
    API: https://api.quran.com/api/v4/verses/uthmani
    """
    try:
        async with httpx.AsyncClient(timeout=30.0) as client:
            url = "https://api.quran.com/api/v4/verses/uthmani"
            params = {
                "page_number": page_number,
                "words": "true",  # Include word-level data
                "per_page": 50  # Max verses per page
            }
            
            print(f"  Fetching page {page_number} from Quran.com API...")
            response = await client.get(url, params=params)
            
            if response.status_code == 200:
                data = response.json()
                return data.get("verses", [])
            else:
                print(f"  ERROR: API returned {response.status_code}")
                return []
                
    except Exception as e:
        print(f"  ERROR fetching page {page_number}: {e}")
        return []


async def update_word_in_database(word_data: dict):
    """
    Update word with page position data in Supabase
    """
    try:
        async with httpx.AsyncClient(timeout=10.0) as client:
            # Find the word in database by surah, ayah, and position
            surah = word_data["surah"]
            ayah = word_data["ayah"]
            position = word_data["position_in_ayah"]
            
            # Get word ID first
            search_url = f"{SUPABASE_URL}/rest/v1/words"
            search_params = {
                "surah": f"eq.{surah}",
                "ayah": f"eq.{ayah}",
                "position": f"eq.{position}",
                "select": "id"
            }
            
            # Try multiple position column names
            for pos_col in ["position", "location", "word_number"]:
                search_params = {
                    "surah": f"eq.{surah}",
                    "ayah": f"eq.{ayah}",
                    pos_col: f"eq.{position}",
                    "select": "id"
                }
                
                search_response = await client.get(
                    search_url,
                    params=search_params,
                    headers=headers
                )
                
                if search_response.status_code == 200:
                    words = search_response.json()
                    if words:
                        word_id = words[0]["id"]
                        
                        # Update the word with page data
                        update_url = f"{SUPABASE_URL}/rest/v1/words"
                        update_params = {"id": f"eq.{word_id}"}
                        update_data = {
                            "page_number": word_data["page_number"],
                            "line_number": word_data["line_number"],
                            "position_in_line": word_data["position_in_line"]
                        }
                        
                        update_response = await client.patch(
                            update_url,
                            params=update_params,
                            json=update_data,
                            headers=headers
                        )
                        
                        if update_response.status_code in [200, 204]:
                            return True
                        else:
                            print(f"    WARN: Update failed for word {word_id}: {update_response.status_code}")
                            return False
            
            print(f"    WARN: Word not found: {surah}:{ayah}:{position}")
            return False
            
    except Exception as e:
        print(f"    ERROR updating word: {e}")
        return False


async def populate_page_data(start_page: int = 1, end_page: int = 604):
    """
    Populate page data for specified range of pages
    
    Args:
        start_page: Starting page number (default: 1)
        end_page: Ending page number (default: 604)
    """
    print("="*60)
    print(f"Populating Mushaf Page Data ({start_page} - {end_page})")
    print("="*60)
    print(f"Supabase URL: {SUPABASE_URL}")
    print()
    
    total_words_updated = 0
    
    for page_num in range(start_page, end_page + 1):
        print(f"\n[Page {page_num}/{end_page}]")
        
        # Fetch verses for this page from Quran.com
        verses = await fetch_page_from_quran_com(page_num)
        
        if not verses:
            print(f"  No verses found for page {page_num}")
            continue
        
        print(f"  Found {len(verses)} verses")
        
        # Process each verse
        words_in_page = 0
        for verse in verses:
            verse_key = verse.get("verse_key", "")  # e.g., "1:1"
            words = verse.get("words", [])
            
            if not words:
                continue
            
            # Process each word
            for word in words:
                word_data = {
                    "surah": int(verse_key.split(":")[0]),
                    "ayah": int(verse_key.split(":")[1]),
                    "position_in_ayah": word.get("position"),
                    "page_number": page_num,
                    "line_number": word.get("line_number", 0),
                    "position_in_line": word.get("position", 0)
                }
                
                # Update in database
                success = await update_word_in_database(word_data)
                if success:
                    words_in_page += 1
                    total_words_updated += 1
        
        print(f"  [OK] Updated {words_in_page} words for page {page_num}")
        
        # Small delay to avoid rate limiting
        await asyncio.sleep(0.1)
    
    print("\n" + "="*60)
    print(f"COMPLETED: Updated {total_words_updated} words total")
    print("="*60)


async def populate_sample_pages():
    """
    Populate only first 10 pages for testing
    """
    print("\n*** SAMPLE MODE: Populating first 10 pages only ***\n")
    await populate_page_data(start_page=1, end_page=10)


async def populate_all_pages():
    """
    Populate all 604 pages (will take some time)
    """
    print("\n*** FULL MODE: Populating all 604 pages ***")
    print("*** This will take 10-20 minutes ***\n")
    
    # Confirm before proceeding
    confirm = input("Continue? (yes/no): ")
    if confirm.lower() != "yes":
        print("Cancelled")
        return
    
    await populate_page_data(start_page=1, end_page=604)


async def main():
    """Main entry point"""
    print("\n" + "="*60)
    print("Mushaf Page Data Population Script")
    print("="*60)
    print("\nOptions:")
    print("1. Populate SAMPLE (first 10 pages) - for testing")
    print("2. Populate ALL (604 pages) - full Mushaf")
    print("3. Populate RANGE (custom range)")
    print()
    
    choice = input("Choose option (1/2/3): ").strip()
    
    if choice == "1":
        await populate_sample_pages()
    elif choice == "2":
        await populate_all_pages()
    elif choice == "3":
        start = int(input("Start page: "))
        end = int(input("End page: "))
        await populate_page_data(start_page=start, end_page=end)
    else:
        print("Invalid choice")


if __name__ == "__main__":
    asyncio.run(main())
