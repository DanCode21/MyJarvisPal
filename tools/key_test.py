#!/usr/bin/env python3
"""Check whether the Picovoice key in config.py still works."""
import sys, os
sys.path.insert(0, os.path.dirname(os.path.dirname(os.path.abspath(__file__))))
from System.config import ACCESS_KEY, WAKEWORD_PATH, RHINO_CONTEXT

print("--- Porcupine (wake word) ---")
try:
    import pvporcupine
    p = pvporcupine.create(access_key=ACCESS_KEY, keyword_paths=[WAKEWORD_PATH])
    print(f"OK  rate={p.sample_rate} Hz  frame_length={p.frame_length}")
    p.delete()
except Exception as e:
    print(f"FAIL  {type(e).__name__}: {e}")

print("\n--- Rhino (intent) ---")
try:
    import pvrhino
    r = pvrhino.create(access_key=ACCESS_KEY, context_path=RHINO_CONTEXT)
    print(f"OK  rate={r.sample_rate} Hz  frame_length={r.frame_length}")
    print("\n=== CONTEXT (the grammar the LLM layer has to replace) ===")
    print(r.context_info)
    r.delete()
except Exception as e:
    print(f"FAIL  {type(e).__name__}: {e}")
