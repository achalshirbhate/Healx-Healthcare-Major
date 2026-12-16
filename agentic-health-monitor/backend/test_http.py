import urllib.request, json
try:
    with urllib.request.urlopen("http://localhost:8000/history", timeout=8) as r:
        d = json.loads(r.read())
        print(f"GET /history: HTTP 200 - {len(d['reports'])} reports - PASS")
except Exception as e:
    if hasattr(e, "read"):
        print(f"GET /history: FAIL - {e.read().decode()}")
    else:
        print(f"GET /history: FAIL - {e}")
