import sys, os
sys.path.insert(0, ".")
os.environ.setdefault("DATABASE_URL","sqlite:///./reports.db")
os.environ.setdefault("GROQ_API_KEY","placeholder")
os.environ.setdefault("SUPABASE_URL","https://placeholder.supabase.co")
os.environ.setdefault("SUPABASE_KEY","placeholder")

from app.db.database import list_reports, init_db
init_db()
r = list_reports()
print(f"list_reports OK: {len(r)} records")
