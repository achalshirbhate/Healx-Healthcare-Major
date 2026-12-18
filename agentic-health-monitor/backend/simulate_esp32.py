"""
simulate_esp32.py
Simulates 5 consecutive ESP32 POST requests to the backend.
Verifies the complete data flow: POST → store → GET /latest → frontend-ready.
Run once to seed data so the website shows live values without physical hardware.
"""
import urllib.request, json, time

BASE = "http://localhost:8000"
readings = [
    {"heartRate": 78, "spo2": 97, "temperature": 25.5,  "deviceId": "ESP32_ROOM_1", "source": "simulated", "fingerDetected": False, "spo2Valid": False, "tempValid": True},
    {"heartRate": 82, "spo2": 98, "temperature": 25.6,  "deviceId": "ESP32_ROOM_1", "source": "simulated", "fingerDetected": False, "spo2Valid": False, "tempValid": True},
    {"heartRate": 75, "spo2": 96, "temperature": 25.5,  "deviceId": "ESP32_ROOM_1", "source": "simulated", "fingerDetected": False, "spo2Valid": False, "tempValid": True},
    {"heartRate": 88, "spo2": 99, "temperature": 25.7,  "deviceId": "ESP32_ROOM_1", "source": "simulated", "fingerDetected": False, "spo2Valid": False, "tempValid": True},
    {"heartRate": 80, "spo2": 97, "temperature": 25.5,  "deviceId": "ESP32_ROOM_1", "source": "simulated", "fingerDetected": False, "spo2Valid": False, "tempValid": True},
]

print("Simulating ESP32 POSTs...")
for i, r in enumerate(readings, 1):
    body  = json.dumps(r).encode()
    req   = urllib.request.Request(f"{BASE}/esp32/vitals", data=body, method="POST",
                                    headers={"Content-Type": "application/json"})
    with urllib.request.urlopen(req, timeout=5) as resp:
        d = json.loads(resp.read())
        print(f"  [{i}] HR={r['heartRate']} SpO2={r['spo2']} Temp={r['temperature']} → {d['message']}")
    time.sleep(0.5)

# Verify latest
with urllib.request.urlopen(f"{BASE}/esp32/vitals/latest", timeout=5) as resp:
    d = json.loads(resp.read())
    latest = d["data"]
    print(f"\nLatest in backend:")
    print(f"  HR       = {latest.get('heartRate')} BPM")
    print(f"  SpO2     = {latest.get('spo2')} %")
    print(f"  Temp     = {latest.get('temperature')} °C")
    print(f"  Device   = {latest.get('deviceId')}")
    print(f"  Stale    = {d.get('stale')}")
    print(f"  Time     = {latest.get('timestamp')}")
    print(f"\n✓ Open http://localhost:5173/symptom-form and click 'Auto-fill from ESP32'")
