"""
test_suite.py — Full integration test suite.
Run from backend/ directory:
  .venv/Scripts/python.exe test_suite.py
"""
import os, sys, json, time
os.environ.setdefault("GROQ_API_KEY",   "placeholder")
os.environ.setdefault("SUPABASE_URL",   "https://placeholder.supabase.co")
os.environ.setdefault("SUPABASE_KEY",   "placeholder")
os.environ.setdefault("DATABASE_URL",   "sqlite:///./reports.db")
sys.path.insert(0, ".")

import urllib.request

BASE = "http://localhost:8000"
results = []

def req(method, path, body=None, timeout=60):
    url = BASE + path
    data = json.dumps(body).encode() if body else None
    r = urllib.request.Request(url, data=data, method=method,
        headers={"Content-Type": "application/json"} if data else {})
    r.timeout = timeout
    with urllib.request.urlopen(r) as resp:
        return json.loads(resp.read()), resp.status

def test(name, fn):
    try:
        fn()
        results.append((name, "PASS", ""))
        print(f"  [PASS] {name}")
    except Exception as e:
        msg = str(e)[:120]
        results.append((name, "FAIL", msg))
        print(f"  [FAIL] {name}: {msg}")

print("\n" + "="*65)
print("MediAI INTEGRATION TEST SUITE")
print("="*65)

# ── 1. Backend startup ────────────────────────────────────────
print("\n[1] Backend Connectivity")
def t_root():
    d, s = req("GET", "/")
    assert s == 200
    assert "running" in d["message"].lower()
test("GET / backend alive", t_root)

# ── 2. ESP32 endpoints ────────────────────────────────────────
print("\n[2] ESP32 Endpoints")
def t_esp32_post():
    d, s = req("POST", "/esp32/vitals", {
        "heartRate": 82, "spo2": 97, "temperature": 36.8,
        "deviceId": "TEST", "fingerDetected": True,
        "spo2Valid": True, "tempValid": True
    })
    assert s == 200 and d["success"]
test("POST /esp32/vitals (normal)", t_esp32_post)

def t_esp32_alert():
    d, s = req("POST", "/esp32/vitals", {
        "heartRate": 95, "spo2": 88, "temperature": 37.0,
        "deviceId": "TEST", "fingerDetected": True,
        "spo2Valid": True, "tempValid": True
    })
    assert len(d["alerts"]) > 0, "Expected low-SpO2 alert"
test("POST /esp32/vitals (alert trigger)", t_esp32_alert)

def t_esp32_latest():
    d, s = req("GET", "/esp32/vitals/latest")
    assert s == 200 and d["success"]
    assert d["data"].get("heartRate") == 95   # last POST was 95
test("GET /esp32/vitals/latest", t_esp32_latest)

def t_esp32_history():
    d, s = req("GET", "/esp32/vitals/history?limit=5")
    assert s == 200 and d["count"] >= 2
test("GET /esp32/vitals/history", t_esp32_history)

# ── 3. /history ───────────────────────────────────────────────
print("\n[3] History Endpoint")
def t_history():
    d, s = req("GET", "/history")
    assert s == 200
    assert "reports" in d
    assert isinstance(d["reports"], list)
test("GET /history (HTTP 200, list)", t_history)

# ── 4. RAG ────────────────────────────────────────────────────
print("\n[4] RAG Retrieval")
from app.rag.vector_store import query_similar_chunks, build_collection

def t_rag_index():
    col = build_collection(force_reindex=False)
    assert col.count() > 0, f"ChromaDB empty: {col.count()}"
test("ChromaDB collection not empty", t_rag_index)

def t_rag_chest():
    chunks = query_similar_chunks("chest pain radiating to arm", top_k=2)
    assert len(chunks) > 0
    assert any("chest_pain" in c["source"] for c in chunks)
test("RAG: chest pain query", t_rag_chest)

def t_rag_fever():
    chunks = query_similar_chunks("fever high temperature neck stiffness", top_k=2)
    assert len(chunks) > 0
    assert any("fever" in c["source"] for c in chunks)
test("RAG: fever query", t_rag_fever)

def t_rag_diabetes():
    chunks = query_similar_chunks("blood sugar hypoglycemia diabetic", top_k=2)
    assert len(chunks) > 0
test("RAG: diabetes query", t_rag_diabetes)

# ── 5. AI pipeline ────────────────────────────────────────────
print("\n[5] AI Agent Pipeline")
def t_analyze():
    d, s = req("POST", "/analyze-symptoms", {
        "name": "Test", "age": 45, "gender": "male",
        "symptoms": "chest pain radiating to left arm with sweating",
        "duration": "30 minutes", "severity": "severe"
    }, timeout=90)
    assert s == 200
    assert len(d["symptom_summary"]) > 10
    assert d["follow_up_needed"] is True
    assert len(d["follow_up_questions"]) >= 3
    assert len(d["relevant_knowledge"]) > 0, "RAG returned 0 chunks in pipeline"
test("POST /analyze-symptoms (full pipeline + RAG)", t_analyze)

def t_final():
    d, s = req("POST", "/final-assessment", {
        "original_data": {
            "name": "Test", "age": 45, "gender": "male",
            "symptoms": "chest pain radiating to left arm with sweating",
            "duration": "30 minutes", "severity": "severe"
        },
        "follow_up_answers": {
            "question_0": "Sharp pain when breathing deeply",
            "question_1": "No recent travel or surgery",
            "question_2": "Symptoms started suddenly",
            "question_3": "No blood in cough",
            "question_4": "No prior cardiac history"
        },
        "symptom_summary": "Patient presents with chest pain and shortness of breath."
    }, timeout=90)
    assert s == 200
    assert d["risk_level"] in ("Low","Medium","High","Emergency")
    assert len(d["possible_conditions"]) > 0
    assert len(d["recommendation"]) > 10
test("POST /final-assessment (full pipeline)", t_final)

# ── 6. Frontend ───────────────────────────────────────────────
print("\n[6] Frontend")
def t_frontend():
    r = urllib.request.urlopen("http://localhost:5173/", timeout=5)
    content = r.read().decode()
    assert r.status == 200
    assert "root" in content
test("GET localhost:5173/ (React app)", t_frontend)

# ── Results ───────────────────────────────────────────────────
print("\n" + "="*65)
print("TEST RESULTS")
print("="*65)
passed = sum(1 for _, s, _ in results if s == "PASS")
failed = sum(1 for _, s, _ in results if s == "FAIL")
for name, status, err in results:
    icon = "✅" if status == "PASS" else "❌"
    line = f"{icon} {status:<4} {name}"
    if err:
        line += f"\n       └─ {err}"
    print(line)
print(f"\n{passed}/{len(results)} PASSED | {failed} FAILED")
print("="*65)
