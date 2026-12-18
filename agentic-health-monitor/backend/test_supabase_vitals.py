"""
test_supabase_vitals.py
Verifies that vitals readings are actually stored in Supabase.
"""
import os, sys
os.environ.setdefault("GROQ_API_KEY",   "placeholder")
os.environ.setdefault("DATABASE_URL",   "sqlite:///./reports.db")
sys.path.insert(0, ".")

from app.core.supabase_client import get_supabase

sb = get_supabase()

# Read the latest 5 vitals rows
result = sb.table("vitals").select("id,device_id,heart_rate,spo2,temperature,source,recorded_at") \
    .order("recorded_at", desc=True).limit(5).execute()

rows = result.data or []
print(f"Vitals rows in Supabase: {len(rows)}")
for r in rows:
    print(f"  id={r['id']} | HR={r['heart_rate']} | SpO2={r['spo2']} | "
          f"Temp={r['temperature']} | source={r['source']} | {r['recorded_at']}")

if rows:
    print("\n✅ Supabase persistence: WORKING")
else:
    print("\n❌ No rows found — Supabase persist may still be failing")
