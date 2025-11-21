#!/usr/bin/env python3
"""
Fix for infinite alignment warm-up loop
Problem: Stuck at "Alignment warm-up for ayah X (score 0.32)" forever
Solution: Add max attempts limit and force emit after threshold
"""

import re
import sys

def fix_alignment_warmup(main_py_path):
    """Apply fix to main.py"""
    
    with open(main_py_path, 'r', encoding='utf-8') as f:
        content = f.read()
    
    # Pattern to find the alignment warm-up section
    old_pattern = r'''        pending = session\.get\("alignment_pending"\)
        patience = session\.get\("alignment_patience", 3\)
        delta = session\.get\("alignment_delta", 0\.05\)
        pending_latest = session\.get\("pending_cooldown", \{\}\)
        cooldown_wait = session\.get\("cooldown_window", 1\.8\)
        allow_emit = True

        if best_ayah != expected:
            session\["alignment_pending"\] = None
        else:
            if pending and pending\.get\("ayah"\) == best_ayah:
                improvement = best_score - pending\.get\("best_score", 0\.0\)
                if improvement < delta and pending\.get\("count", 1\) < patience and best_score < \(min_confidence \+ delta\):
                    pending\["count"\] = pending\.get\("count", 1\) \+ 1
                    pending\["best_score"\] = max\(pending\.get\("best_score", 0\.0\), best_score\)
                    session\["alignment_pending"\] = pending
                    print\(f"⏳ Alignment pending for ayah \{best_ayah\} \(Δ=\{improvement:\.3f\}, \{pending\['count'\]\}/\{patience\}\)"\)
                    consume_buffer\(max\(1, min\(slice_end // 4, required_samples // 2\)\)\)
                    return

                pending\["best_score"\] = max\(pending\.get\("best_score", 0\.0\), best_score\)
                session\["alignment_pending"\] = pending
            else:
                session\["alignment_pending"\] = \{"ayah": best_ayah, "best_score": best_score, "count": 1\}
                if best_score < \(min_confidence \+ delta\):
                    print\(f"⏳ Alignment warm-up for ayah \{best_ayah\} \(score \{best_score:\.2f\}\)"\)
                    consume_buffer\(max\(1, min\(slice_end // 4, required_samples // 2\)\)\)
                    allow_emit = False'''
    
    new_code = '''        pending = session.get("alignment_pending")
        patience = session.get("alignment_patience", 3)
        delta = session.get("alignment_delta", 0.05)
        max_warmup_attempts = session.get("max_warmup_attempts", 5)  # ✅ NEW: Limit warm-up attempts
        pending_latest = session.get("pending_cooldown", {})
        cooldown_wait = session.get("cooldown_window", 1.8)
        allow_emit = True

        if best_ayah != expected:
            session["alignment_pending"] = None
        else:
            if pending and pending.get("ayah") == best_ayah:
                improvement = best_score - pending.get("best_score", 0.0)
                warmup_attempts = pending.get("warmup_attempts", 0)
                
                # ✅ FIX: Force emit after max attempts even if score is low
                if warmup_attempts >= max_warmup_attempts:
                    print(f"✅ Warm-up complete after {warmup_attempts} attempts (score {best_score:.2f}) - forcing emit")
                    session["alignment_pending"] = None
                    allow_emit = True
                elif improvement < delta and pending.get("count", 1) < patience and best_score < (min_confidence + delta):
                    pending["count"] = pending.get("count", 1) + 1
                    pending["best_score"] = max(pending.get("best_score", 0.0), best_score)
                    pending["warmup_attempts"] = warmup_attempts + 1
                    session["alignment_pending"] = pending
                    print(f"⏳ Alignment pending for ayah {best_ayah} (Δ={improvement:.3f}, {pending['count']}/{patience}, attempts={warmup_attempts + 1}/{max_warmup_attempts})")
                    consume_buffer(max(1, min(slice_end // 4, required_samples // 2)))
                    return
                else:
                    pending["best_score"] = max(pending.get("best_score", 0.0), best_score)
                    session["alignment_pending"] = None
            else:
                session["alignment_pending"] = {"ayah": best_ayah, "best_score": best_score, "count": 1, "warmup_attempts": 1}
                
                # ✅ FIX: Only warm-up if score is very low (< min_confidence)
                if best_score < min_confidence:
                    print(f"⏳ Alignment warm-up for ayah {best_ayah} (score {best_score:.2f}, attempt 1/{max_warmup_attempts})")
                    consume_buffer(max(1, min(slice_end // 4, required_samples // 2)))
                    allow_emit = False
                else:
                    # Score is acceptable, skip warm-up
                    print(f"✅ Score acceptable ({best_score:.2f}), skipping warm-up")
                    session["alignment_pending"] = None'''
    
    # Check if pattern exists
    if re.search(old_pattern, content, re.MULTILINE):
        content = re.sub(old_pattern, new_code, content, flags=re.MULTILINE)
        
        # Write back
        with open(main_py_path, 'w', encoding='utf-8') as f:
            f.write(content)
        
        print("[OK] Fix applied successfully!")
        print("Changes:")
        print("  1. Added max_warmup_attempts limit (default: 5)")
        print("  2. Force emit after 5 attempts even if score is low")
        print("  3. Only warm-up if score < min_confidence (not min_confidence + delta)")
        print("  4. Added attempt counter in pending state")
        return True
    else:
        print("[ERROR] Pattern not found. Manual fix required.")
        print("Please check if the code has already been modified.")
        return False

if __name__ == "__main__":
    import os
    
    # Get main.py path
    script_dir = os.path.dirname(os.path.abspath(__file__))
    main_py = os.path.join(script_dir, "app", "main.py")
    
    if not os.path.exists(main_py):
        print(f"[ERROR] File not found: {main_py}")
        sys.exit(1)
    
    print(f"Applying fix to: {main_py}")
    success = fix_alignment_warmup(main_py)
    
    if success:
        print("\nFix complete! Restart backend to apply changes:")
        print("   python -m app.main")
    else:
        print("\n[WARNING] Manual fix required. See FIX_ALIGNMENT_STUCK.md for instructions.")
    
    sys.exit(0 if success else 1)
