"""
Run SQL Migration Script via Supabase
"""
import os
import httpx
from pathlib import Path
from dotenv import load_dotenv

# Get script directory
SCRIPT_DIR = Path(__file__).parent
load_dotenv(SCRIPT_DIR / ".env")

SUPABASE_URL = os.getenv("SUPABASE_URL", "")
SUPABASE_SERVICE_KEY = os.getenv("SUPABASE_SERVICE_KEY", "")

if not SUPABASE_URL or not SUPABASE_SERVICE_KEY:
    print("ERROR: Supabase credentials not found in .env")
    exit(1)

# Read migration SQL
migration_file = SCRIPT_DIR / "migrations" / "001_add_mushaf_page_columns.sql"
with open(migration_file, "r", encoding="utf-8") as f:
    sql_script = f.read()

print("="*60)
print("Running Database Migration")
print("="*60)
print(f"Supabase URL: {SUPABASE_URL}")
print()

# Split SQL into individual statements (skip comments)
statements = []
current_statement = []

for line in sql_script.split("\n"):
    line = line.strip()
    
    # Skip comments and empty lines
    if line.startswith("--") or not line:
        continue
    
    current_statement.append(line)
    
    # Execute when semicolon found
    if line.endswith(";"):
        statements.append(" ".join(current_statement))
        current_statement = []

print(f"Found {len(statements)} SQL statements to execute\n")

# Execute each statement
headers = {
    "apikey": SUPABASE_SERVICE_KEY,
    "Authorization": f"Bearer {SUPABASE_SERVICE_KEY}",
    "Content-Type": "application/json"
}

success_count = 0
error_count = 0

with httpx.Client(timeout=30.0) as client:
    for i, stmt in enumerate(statements, 1):
        # Skip empty statements
        if not stmt.strip():
            continue
        
        print(f"[{i}/{len(statements)}] Executing: {stmt[:80]}...")
        
        try:
            # Use PostgREST SQL query endpoint
            response = client.post(
                f"{SUPABASE_URL}/rest/v1/rpc/exec_sql",
                json={"query": stmt},
                headers=headers
            )
            
            # Try alternative method if rpc doesn't work
            if response.status_code == 404:
                # Direct table manipulation via ALTER might need different approach
                # For Supabase, we need to use their SQL Editor or psql
                print(f"  [!] Cannot execute via API (needs SQL Editor or psql)")
                print(f"  [i] Statement: {stmt[:100]}")
                continue
            
            if response.status_code in [200, 201, 204]:
                print(f"  [OK] Success")
                success_count += 1
            else:
                print(f"  [ERROR] {response.status_code} - {response.text[:100]}")
                error_count += 1
                
        except Exception as e:
            print(f"  [ERROR] Exception: {e}")
            error_count += 1

print("\n" + "="*60)
print("Migration Summary")
print("="*60)
print(f"Success: {success_count}")
print(f"Errors: {error_count}")
print()

if error_count > 0:
    print("[!] Some statements failed via API")
    print("Please run the migration manually via Supabase SQL Editor:")
    print("1. Go to https://supabase.com/dashboard")
    print("2. Select your project")
    print("3. Open SQL Editor")
    print("4. Copy-paste contents of migrations/001_add_mushaf_page_columns.sql")
    print("5. Click 'Run'")
    print()
    print("After that, run: python populate_page_data.py")
else:
    print("[OK] Migration completed!")
    print("Next step: python populate_page_data.py")
