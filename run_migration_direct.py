"""
Run Migration via Direct PostgreSQL Connection
"""
import os
import asyncio
import asyncpg
from dotenv import load_dotenv
from pathlib import Path

SCRIPT_DIR = Path(__file__).parent
load_dotenv(SCRIPT_DIR / ".env")

SUPABASE_URL = os.getenv("SUPABASE_URL", "")
SUPABASE_SERVICE_KEY = os.getenv("SUPABASE_SERVICE_KEY", "")

if not SUPABASE_URL or not SUPABASE_SERVICE_KEY:
    print("ERROR: Supabase credentials not found")
    exit(1)

# Extract database connection info from Supabase URL
# Format: https://PROJECT_ID.supabase.co
project_id = SUPABASE_URL.split("//")[1].split(".")[0]

# Supabase PostgreSQL connection
# Format: postgresql://postgres:[PASSWORD]@db.PROJECT_ID.supabase.co:5432/postgres
DB_PASSWORD = SUPABASE_SERVICE_KEY  # Service key can sometimes be used as password

# Construct connection string
DATABASE_URL = f"postgresql://postgres.{project_id}:{DB_PASSWORD}@aws-0-ap-southeast-1.pooler.supabase.com:6543/postgres"

print("="*60)
print("Running Database Migration (Direct Connection)")
print("="*60)
print(f"Project ID: {project_id}")
print()

async def run_migration():
    try:
        print("Connecting to database...")
        
        # Try to connect
        conn = await asyncpg.connect(DATABASE_URL)
        print("[OK] Connected!")
        print()
        
        # Execute migration statements
        print("Running migration...")
        
        # Add columns
        await conn.execute("""
            ALTER TABLE words ADD COLUMN IF NOT EXISTS page_number INT;
        """)
        print("[OK] Added page_number column")
        
        await conn.execute("""
            ALTER TABLE words ADD COLUMN IF NOT EXISTS line_number INT;
        """)
        print("[OK] Added line_number column")
        
        await conn.execute("""
            ALTER TABLE words ADD COLUMN IF NOT EXISTS position_in_line INT;
        """)
        print("[OK] Added position_in_line column")
        
        # Add indexes
        await conn.execute("""
            CREATE INDEX IF NOT EXISTS idx_words_page_line 
            ON words(page_number, line_number, position_in_line) 
            WHERE page_number IS NOT NULL;
        """)
        print("[OK] Created idx_words_page_line index")
        
        await conn.execute("""
            CREATE INDEX IF NOT EXISTS idx_words_page 
            ON words(page_number) 
            WHERE page_number IS NOT NULL;
        """)
        print("[OK] Created idx_words_page index")
        
        # Create quran_pages table
        await conn.execute("""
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
        """)
        print("[OK] Created quran_pages table")
        
        await conn.close()
        
        print()
        print("="*60)
        print("[OK] Migration completed successfully!")
        print("="*60)
        print()
        print("Next step: python populate_page_data.py")
        
    except asyncpg.InvalidPasswordError:
        print("[ERROR] Authentication failed")
        print()
        print("The service key cannot be used directly for database connection.")
        print("Please use the Database Password from Supabase Settings.")
        print()
        print("To get the password:")
        print("1. Go to: https://supabase.com/dashboard/project/" + project_id + "/settings/database")
        print("2. Look for 'Database Password'")
        print("3. Add it to .env as: DATABASE_PASSWORD=your_password")
        print()
        
    except Exception as e:
        print(f"[ERROR] {type(e).__name__}: {e}")
        print()
        print("Please run migration manually in Supabase SQL Editor:")
        print("https://supabase.com/dashboard/project/" + project_id + "/sql")
        print()
        print("SQL to run:")
        print("-" * 60)
        with open(SCRIPT_DIR / "migrations" / "001_add_mushaf_page_columns.sql", "r") as f:
            print(f.read()[:500])
        print("-" * 60)

if __name__ == "__main__":
    asyncio.run(run_migration())
