import urllib.request, json

# Simulate ESP32 sending temperature (DS18B20 connected)
body = json.dumps({
    "heartRate": 82, "spo2": 97, "temperature": 27.0,
    "deviceId": "ESP32_ROOM_1", "source": "simulated",
    "fingerDetected": False, "spo2Valid": False, "tempValid": True
}).encode()

req = urllib.request.Request(
    "http://localhost:8000/esp32/vitals",
    data=body, method="POST",
    headers={"Content-Type": "application/json"}
)
with urllib.request.urlopen(req, timeout=5) as r:
    d = json.loads(r.read())
    print("POST:", d["success"], "| source:", d["source"])

# Check latest
with urllib.request.urlopen("http://localhost:8000/esp32/vitals/latest", timeout=5) as r:
    latest = json.loads(r.read())["data"]
    print("Latest HR   :", latest.get("heartRate"))
    print("Latest SpO2 :", latest.get("spo2"))
    print("Latest Temp :", latest.get("temperature"))
    print("tempValid   :", latest.get("tempValid"))
    print()
    print("All fields present:", "heartRate" in latest, "spo2" in latest, "temperature" in latest)
