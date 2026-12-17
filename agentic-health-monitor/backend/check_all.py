import urllib.request, json, sqlite3, os, sys

results = []

def chk(label, fn):
    try:
        fn()
        results.append(("PASS", label))
        print(f"  OK   {label}")
    except Exception as e:
        results.append(("FAIL", label + " — " + str(e)[:90]))
        print(f"  FAIL {label}: {str(e)[:90]}")

def http(method, path, body=None, timeout=10):
    url = "http://localhost:8000" + path
    data = json.dumps(body).encode() if body else None
    r = urllib.request.Request(url, data=data, method=method,
        headers={"Content-Type":"application/json"} if data else {})
    r.timeout = timeout
    with urllib.request.urlopen(r) as resp:
        return json.loads(resp.read()), resp.status

print("\n── BACKEND ─────────────────────────────")

chk("GET /  (backend alive)",
    lambda: (lambda d,s: (None if s==200 and "running" in d["message"] else (_ for _ in ()).throw(AssertionError(d))))(
        *http("GET","/")))

chk("GET /esp32/vitals/latest",
    lambda: (lambda d,s: (None if s==200 and d["success"] else (_ for _ in ()).throw(AssertionError(s))))(
        *http("GET","/esp32/vitals/latest")))

chk("POST /esp32/vitals (simulate sensor)",
    lambda: (lambda d,s: (None if d["success"] else (_ for _ in ()).throw(AssertionError(d["message"]))))(
        *http("POST","/esp32/vitals",{"heartRate":78,"spo2":98,"temperature":36.6,
            "deviceId":"TEST","fingerDetected":True,"spo2Valid":True,"tempValid":True})))

chk("GET /history  (HTTP 200)",
    lambda: (lambda d,s: (None if s==200 and "reports" in d else (_ for _ in ()).throw(AssertionError(s))))(
        *http("GET","/history")))

print("\n── DATABASE ────────────────────────────")

db_path = r"e:\SEM-6\major\Health-Monitoring-System-Using-Cloud-main\agentic-health-monitor\backend\reports.db"
def chk_db():
    conn = sqlite3.connect(db_path)
    cols = {r[1] for r in conn.execute("PRAGMA table_info(reports)").fetchall()}
    needed = {"id","name","symptoms","risk_level","heart_rate","spo2","urgency"}
    missing = needed - cols
    if missing:
        raise AssertionError(f"Missing columns: {missing}")
    count = conn.execute("SELECT COUNT(*) FROM reports").fetchone()[0]
    print(f"       reports table: {len(cols)} columns, {count} rows")
    conn.close()
chk("SQLite schema (all columns present)", chk_db)

print("\n── RAG / CHROMADB ───────────────────────")
sys.path.insert(0, r"e:\SEM-6\major\Health-Monitoring-System-Using-Cloud-main\agentic-health-monitor\backend")
os.environ.setdefault("GROQ_API_KEY","placeholder")
os.environ.setdefault("SUPABASE_URL","https://placeholder.supabase.co")
os.environ.setdefault("SUPABASE_KEY","placeholder")
os.environ.setdefault("DATABASE_URL","sqlite:///./reports.db")
from app.rag.vector_store import query_similar_chunks, get_collection
def chk_rag():
    col = get_collection()
    n = col.count()
    if n == 0:
        raise AssertionError("ChromaDB empty — reindex needed")
    chunks = query_similar_chunks("chest pain radiating to arm", top_k=2)
    if not chunks:
        raise AssertionError("No chunks returned for chest pain query")
    print(f"       ChromaDB: {n} chunks | top={chunks[0]['source']} score={chunks[0]['score']:.3f}")
chk("RAG retrieval (chest pain)", chk_rag)

print("\n── FRONTEND ─────────────────────────────")
def chk_fe():
    r = urllib.request.urlopen("http://localhost:5173/", timeout=5)
    body = r.read().decode()
    if r.status != 200:
        raise AssertionError(f"HTTP {r.status}")
    if "root" not in body:
        raise AssertionError("React root not found")
chk("GET localhost:5173/ (React app)", chk_fe)

print("\n── SUPABASE ─────────────────────────────")
def chk_supabase():
    import urllib.request
    key  = "sb_publishable_ADV64wExH2DMYrYREEeTRQ_P5luNQ3q"
    url  = "https://lnzrwbhyxyjtkqehqbjp.supabase.co/auth/v1/health"
    req2 = urllib.request.Request(url, headers={"apikey": key})
    req2.timeout = 8
    try:
        with urllib.request.urlopen(req2) as resp:
            print(f"       Supabase auth: HTTP {resp.status}")
    except Exception as e:
        code = getattr(getattr(e,"response",None),"status",None) or str(e)
        # 401 = key accepted, endpoint needs auth = project is reachable
        if "401" in str(e) or "400" in str(e):
            print(f"       Supabase auth: reachable (HTTP {code})")
        else:
            raise
chk("Supabase project reachable", chk_supabase)

print("\n────────────────────────────────────────")
passed = sum(1 for s,_ in results if s=="PASS")
print(f"  {passed}/{len(results)} checks passed")
for s,l in results:
    icon = "✅" if s=="PASS" else "❌"
    print(f"  {icon}  {l}")
