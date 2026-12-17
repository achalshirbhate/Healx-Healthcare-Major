"""
test_esp32_integration.py
Complete ESP32 hardware integration test suite.
Tests the new source field, simulated vs real labelling, all new endpoints.
Run from backend/ directory:
  .venv/Scripts/python.exe test_esp32_integration.py
"""
import os, sys, json, time
os.environ.setdefault("GROQ_API_KEY",   "placeholder")
os.environ.setdefault("SUPABASE_URL",   "https://placeholder.supabase.co")
os.environ.setdefault("SUPABASE_KEY",   "placeholder")
os.environ.setdefault("DATABASE_URL",   "sqlite:///./reports.db")
sys.path.insert(0, ".")

import urllib.request, urllib.error

BASE = "http://localhost:8000"
results = []

def req(method, path, body=None, timeout=15):
    url = BASE + path
    data = json.dumps(body).encode() if body else None
    r = urllib.request.Request(
        url, data=data, method=method,
        headers={"Content-Type": "application/json"} if data else {}
    )
    r.timeout = timeout
    with urllib.request.urlopen(r) as resp:
        return json.loads(resp.read()), resp.status

def test(name, fn):
    try:
        fn()
        results.append(("PASS", name))
        print(f"  [PASS] {name}")
    except Exception as e:
        results.append(("FAIL", f"{name} — {str(e)[:100]}"))
        print(f"  [FAIL] {name}: {str(e)[:100]}")

print("\n" + "="*65)
print("ESP32 HARDWARE INTEGRATION TEST SUITE")
print("="*65)

# ── Backend health ────────────────────────────────────────────
print("\n[1] Backend")
def t_root():
    d, s = req("GET", "/")
    assert s == 200 and "running" in d["message"].lower()
test("GET / backend alive", t_root)

# ── Simulated payload (matches new firmware v4.0) ────────────
print("\n[2] POST /esp32/vitals — simulated payload")
SIM_PAYLOAD = {
    "heartRate": 78, "spo2": 97, "temperature": 29.45,
    "deviceId": "ESP32_ROOM_1",
    "source": "simulated",
    "fingerDetected": False, "spo2Valid": False, "tempValid": True
}

def t_post_simulated():
    d, s = req("POST", "/esp32/vitals", SIM_PAYLOAD)
    assert s == 200 and d["success"]
    assert d["source"] == "simulated", f"Expected source=simulated, got {d['source']}"
test("POST simulated payload accepted", t_post_simulated)

def t_no_alerts_simulated():
    # Even extreme HR/SpO2 values should not trigger alerts when source=simulated
    d, s = req("POST", "/esp32/vitals", {
        **SIM_PAYLOAD,
        "heartRate": 150,   # would trigger alert if real
        "spo2": 85,         # would trigger alert if real
        "temperature": 36.5,
    })
    assert d["alerts"] == [], f"Simulated data must not trigger HR/SpO2 alerts, got: {d['alerts']}"
test("No HR/SpO2 alerts for simulated data", t_no_alerts_simulated)

def t_temp_alert_still_fires():
    # Temperature IS real even when source=simulated, so its alert must fire
    d, s = req("POST", "/esp32/vitals", {
        **SIM_PAYLOAD,
        "temperature": 39.2,   # above 38.5 threshold
        "tempValid": True,
    })
    assert any("Temperature" in a for a in d["alerts"]), \
        f"Temperature alert must fire for real high temp, got: {d['alerts']}"
test("Temperature alert fires even with simulated source", t_temp_alert_still_fires)

# ── Real payload ──────────────────────────────────────────────
print("\n[3] POST /esp32/vitals — real payload")
def t_post_real():
    d, s = req("POST", "/esp32/vitals", {
        "heartRate": 82, "spo2": 98, "temperature": 36.8,
        "deviceId": "ESP32_ROOM_1",
        "source": "real",
        "fingerDetected": True, "spo2Valid": True, "tempValid": True
    })
    assert s == 200 and d["source"] == "real"
test("POST real payload accepted", t_post_real)

def t_hr_alert_fires_for_real():
    d, s = req("POST", "/esp32/vitals", {
        "heartRate": 135, "spo2": 98, "temperature": 36.5,
        "deviceId": "ESP32_ROOM_1", "source": "real",
        "fingerDetected": True, "spo2Valid": True, "tempValid": True
    })
    assert any("Heart Rate" in a for a in d["alerts"]), \
        f"HR alert must fire for real high HR, got: {d['alerts']}"
test("High HR alert fires for real data", t_hr_alert_fires_for_real)

# ── Missing temperature — should NOT POST ─────────────────────
print("\n[4] Invalid/missing temperature")
def t_missing_temp_accepted():
    # Backend accepts missing temperature gracefully (firmware skips POST,
    # but if someone sends null we handle it)
    d, s = req("POST", "/esp32/vitals", {
        "heartRate": 78, "spo2": 97,
        "deviceId": "ESP32_ROOM_1", "source": "simulated",
        "fingerDetected": False, "spo2Valid": False, "tempValid": False
    })
    assert s == 200 and d["success"]
test("POST without temperature field handled", t_missing_temp_accepted)

# ── GET endpoints ─────────────────────────────────────────────
print("\n[5] GET endpoints")
def t_latest():
    d, s = req("GET", "/esp32/vitals/latest")
    assert s == 200 and d["success"]
    # source field must be present in stored record
    assert "source" in d["data"], f"source missing from latest: {list(d['data'].keys())}"
test("GET /esp32/vitals/latest has source field", t_latest)

def t_history():
    d, s = req("GET", "/esp32/vitals/history?limit=10")
    assert s == 200 and d["count"] > 0
    # Every record must have a source field
    for rec in d["data"]:
        assert "source" in rec, f"Record missing source: {rec}"
test("GET /esp32/vitals/history all records have source", t_history)

def t_status():
    d, s = req("GET", "/esp32/vitals/status")
    assert s == 200 and d["success"]
    assert "status" in d and "devices" in d
    assert d["status"]["deviceCount"] >= 1
    # latestSource must reflect what we sent
    assert d["status"]["latestSource"] in ("simulated","real","unknown"), \
        f"Unexpected latestSource: {d['status']['latestSource']}"
test("GET /esp32/vitals/status (new endpoint)", t_status)

def t_device():
    d, s = req("GET", "/esp32/vitals/device/ESP32_ROOM_1?limit=5")
    assert s == 200 and d["success"]
    assert d["deviceId"] == "ESP32_ROOM_1"
    assert d["count"] > 0
test("GET /esp32/vitals/device/{id} (new endpoint)", t_device)

def t_device_404():
    try:
        req("GET", "/esp32/vitals/device/NONEXISTENT_DEVICE")
        assert False, "Expected 404"
    except urllib.error.HTTPError as e:
        assert e.code == 404
test("GET /esp32/vitals/device/{unknown_id} → 404", t_device_404)

# ── Frontend ──────────────────────────────────────────────────
print("\n[6] Frontend")
def t_frontend():
    r = urllib.request.urlopen("http://localhost:5173/", timeout=5)
    assert r.status == 200 and "root" in r.read().decode()
test("GET localhost:5173/ React app", t_frontend)

# ── Supabase reachability ─────────────────────────────────────
print("\n[7] Supabase")
def t_supabase():
    wc = urllib.request.Request(
        "https://lnzrwbhyxyjtkqehqbjp.supabase.co/rest/v1/",
        headers={"apikey": "sb_publishable_ADV64wExH2DMYrYREEeTRQ_P5luNQ3q"}
    )
    try:
        urllib.request.urlopen(wc, timeout=8)
    except urllib.error.HTTPError as e:
        assert e.code in (200, 400, 401, 403), f"Unexpected HTTP {e.code}"
test("Supabase project reachable", t_supabase)

# ── Summary ───────────────────────────────────────────────────
print("\n" + "="*65)
passed = sum(1 for s, _ in results if s == "PASS")
failed = sum(1 for s, _ in results if s == "FAIL")
for s, name in results:
    icon = "✅" if s == "PASS" else "❌"
    print(f"  {icon} {s:<4}  {name}")
print(f"\n  {passed}/{len(results)} PASSED | {failed} FAILED")
print("="*65)
