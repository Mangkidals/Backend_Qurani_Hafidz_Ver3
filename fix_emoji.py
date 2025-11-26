# Fix emoji encoding issues in Python files
import os

# Emoji replacement map
EMOJI_MAP = {
    '🔍': '[>]',
    '🎯': '[*]',
    '🖥️': '[PC]',
    '🔧': '[+]',
    '💾': '[DISK]',
    '✅': '[OK]',
    '⚠️': '[!]',
    '🔄': '[~]',
    '⏱️': '[TIME]',
    '📥': '[DOWN]',
    '📤': '[UP]',
    '❌': '[X]',
}

def remove_emojis_from_file(filepath):
    """Remove emoji characters from a Python file"""
    print(f"Processing: {filepath}")
    
    with open(filepath, 'r', encoding='utf-8') as f:
        content = f.read()
    
    # Replace emojis with ASCII
    original = content
    for emoji, replacement in EMOJI_MAP.items():
        content = content.replace(emoji, replacement)
    
    if content != original:
        with open(filepath, 'w', encoding='utf-8') as f:
            f.write(content)
        print(f"  Fixed: {filepath}")
        return True
    else:
        print(f"  No changes needed")
        return False

# Fix whisper_service.py
app_dir = os.path.join(os.path.dirname(__file__), 'app')
whisper_file = os.path.join(app_dir, 'whisper_service.py')

if os.path.exists(whisper_file):
    remove_emojis_from_file(whisper_file)
    print("\nDone! Emojis replaced with ASCII characters.")
else:
    print(f"File not found: {whisper_file}")
