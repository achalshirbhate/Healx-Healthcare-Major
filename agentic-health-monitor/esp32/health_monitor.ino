/*
 * ============================================================
 *  MediAI – ESP32 Health Monitor v4.0
 *  Dual WiFi Support: AchalS + Tuljai
 *  Real DS18B20 temperature | Simulated HR & SpO2
 * ============================================================
 *
 *  Hardware wiring:
 *    MAX30102  SDA → GPIO 21
 *    MAX30102  SCL → GPIO 22
 *    MAX30102  VCC → 3.3V  |  GND → GND
 *    DS18B20   DAT → GPIO 4
 *    DS18B20   VCC → 3.3V  |  GND → GND
 *    DS18B20   4.7kΩ pull-up between DAT and 3.3V (REQUIRED)
 *
 *  DATA SOURCES — clearly documented:
 *    temperature  → REAL reading from DS18B20 sensor (±0.5°C)
 *    heartRate    → SIMULATED random value (65–100 BPM) for software testing
 *    spo2         → SIMULATED random value (95–100 %) for software testing
 *    source       → "simulated" (HR/SpO2) or "real" (all three real sensors)
 *
 *  IMPORTANT:
 *    HR and SpO2 are intentionally random to allow software-level testing
 *    without physical finger contact. The source field in every POST payload
 *    identifies this so the backend and frontend can label them correctly.
 *    DS18B20 temperature is NEVER replaced with a dummy value.
 *    If the DS18B20 is disconnected, the reading is -999 and the payload
 *    is skipped entirely (no POST sent for that cycle).
 *
 *  Network setup:
 *    Both AchalS and Tuljai share the same backend IP because the ESP32
 *    is always on the same PC hotspot.
 *    Update SERVER_URL with your PC's current IPv4 address (run ipconfig).
 * ============================================================
 */

#include <Wire.h>
#include <WiFi.h>
#include <HTTPClient.h>
#include <ArduinoJson.h>
#include <MAX30105.h>
#include <OneWire.h>
#include <DallasTemperature.h>

// ==========================================
// WIFI CONFIGURATION — DUAL NETWORK
// ==========================================

struct NetworkProfile {
  const char* ssid;
  const char* password;
};

const NetworkProfile NETWORKS[] = {
  { "AchalS",  "achal789"      },
  { "Tuljai-02",  "Samsung@1996"  },
};
const int WIFI_COUNT = sizeof(NETWORKS) / sizeof(NETWORKS[0]);

// ==========================================
// BACKEND CONFIGURATION
// ==========================================
// SERVER_URL: HTTP endpoint of your FastAPI backend.
// Update the IP to your PC's current IPv4 address:
//   Windows: run  ipconfig  → look for "IPv4 Address" under Wi-Fi
//   This must be updated whenever your hotspot IP changes.
// ==========================================

const char* SERVER_URL = "http://10.96.173.145:8000/esp32/vitals";
const char* DEVICE_ID  = "ESP32_ROOM_1";

// ==========================================
// TIMING
// ==========================================

const unsigned long SEND_INTERVAL = 3000;   // ms — matches frontend poll interval
unsigned long       lastSendTime  = 0;

// ==========================================
// DS18B20 TEMPERATURE — REAL SENSOR
// ==========================================

#define ONE_WIRE_BUS 4
OneWire           oneWire(ONE_WIRE_BUS);
DallasTemperature tempSensor(&oneWire);

// ==========================================
// MAX30102 — PRESENT BUT USING SIMULATED DATA
// ==========================================
// The MAX30102 is initialized so we can detect whether it is physically
// present. HR and SpO2 values are still generated randomly for testing.
// When real readings are needed, replace generateRandomVitals() with
// actual beat-detection and R-ratio SpO2 algorithms.
// ==========================================

MAX30105 particleSensor;
bool     sensorFound = false;

// ==========================================
// VITAL VALUES
// ==========================================

int heartRate = 0;
int spo2      = 0;

// ==========================================
// WIFI STATE
// ==========================================

int connectedNetwork = -1;

// ==========================================
// connectWiFi()
// Tries each network in order. Stops at the first successful connection.
// ==========================================

void connectWiFi() {
  if (WiFi.status() == WL_CONNECTED) return;

  Serial.println("\n[WiFi] Searching for available networks...");

  WiFi.disconnect();
  delay(300);
  WiFi.mode(WIFI_STA);

  for (int i = 0; i < WIFI_COUNT; i++) {
    Serial.print("[WiFi] Trying: ");
    Serial.println(NETWORKS[i].ssid);

    WiFi.begin(NETWORKS[i].ssid, NETWORKS[i].password);

    int attempts = 0;
    while (WiFi.status() != WL_CONNECTED && attempts < 20) {
      delay(500);
      Serial.print(".");
      attempts++;
    }

    if (WiFi.status() == WL_CONNECTED) {
      connectedNetwork = i;
      Serial.println("\n[WiFi] Connected!");
      Serial.print("[WiFi] Network : "); Serial.println(NETWORKS[i].ssid);
      Serial.print("[WiFi] ESP32 IP: "); Serial.println(WiFi.localIP());
      Serial.print("[WiFi] Signal  : "); Serial.print(WiFi.RSSI()); Serial.println(" dBm");
      Serial.print("[WiFi] Server  : "); Serial.println(SERVER_URL);
      return;
    }

    Serial.print("\n[WiFi] ");
    Serial.print(NETWORKS[i].ssid);
    Serial.println(" unavailable.");
    WiFi.disconnect();
    delay(300);
  }

  connectedNetwork = -1;
  Serial.println("[WiFi] No network available. Will retry on next loop.");
}

// ==========================================
// readTemperature()
// Returns actual DS18B20 reading in °C.
// Returns -999.0 on sensor error or disconnection.
// NEVER replaced with random/dummy values.
// ==========================================

float readTemperature() {
  tempSensor.requestTemperatures();
  float t = tempSensor.getTempCByIndex(0);

  // DEVICE_DISCONNECTED_C = -127
  if (t == DEVICE_DISCONNECTED_C) {
    Serial.println("[DS18B20] DISCONNECTED — no reading sent this cycle");
    return -999.0;
  }

  // 85°C is the DS18B20 power-on reset / communication error value
  if (t == 85.0) {
    Serial.println("[DS18B20] INVALID READING (85°C error code) — skipping");
    return -999.0;
  }

  return t;
}

// ==========================================
// generateRandomVitals()
// Produces simulated HR and SpO2 for software testing.
// Clearly labelled as SIMULATED in the POST payload via source="simulated".
// Replace this function with real sensor algorithms when ready.
// ==========================================

void generateRandomVitals() {
  heartRate = random(65, 101);  // 65–100 BPM  (simulated)
  spo2      = random(95, 101);  // 95–100 %    (simulated)
}

// ==========================================
// sendVitals()
// Sends a JSON POST to the FastAPI backend.
// The source field tells the backend whether HR/SpO2 are real or simulated.
// ==========================================

void sendVitals(float temperature) {
  if (WiFi.status() != WL_CONNECTED) {
    Serial.println("[HTTP] No WiFi — skipping this cycle");
    return;
  }

  HTTPClient http;
  http.begin(SERVER_URL);
  http.addHeader("Content-Type", "application/json");
  http.setTimeout(5000);

  JsonDocument doc;

  // SIMULATED values — clearly flagged
  doc["heartRate"] = heartRate;
  doc["spo2"]      = spo2;

  // REAL value from DS18B20
  doc["temperature"] = temperature;

  // Device identifier
  doc["deviceId"] = DEVICE_ID;

  // Source flag: "simulated" because HR and SpO2 are random.
  // Change to "real" only when real MAX30102 algorithms are implemented.
  doc["source"] = "simulated";

  // Quality flags — always false for HR/SpO2 since they are simulated.
  // tempValid = true because DS18B20 is real (we only call sendVitals
  // when temperature is a valid reading).
  doc["fingerDetected"] = false;    // no real finger detection
  doc["spo2Valid"]      = false;    // simulated, not validated
  doc["tempValid"]      = true;     // DS18B20 real reading

  String body;
  serializeJson(doc, body);

  Serial.print("[HTTP] POST → ");
  Serial.println(body);

  int code = http.POST(body);

  if (code == 200 || code == 201) {
    Serial.println("[HTTP] ✓ Sent successfully");
  } else if (code > 0) {
    Serial.print("[HTTP] Response code: ");
    Serial.println(code);
    Serial.println("[HTTP] Tip: run ipconfig and update SERVER_URL with current PC IP");
  } else {
    Serial.print("[HTTP] Connection error: ");
    Serial.println(http.errorToString(code));
    Serial.println("[HTTP] Tip: ensure PC and ESP32 are on the same WiFi network");
  }

  http.end();
}

// ==========================================
// SETUP
// ==========================================

void setup() {
  Serial.begin(115200);
  delay(1000);

  randomSeed(micros());

  Serial.println("\n========================================");
  Serial.println("  MediAI ESP32 Health Monitor v4.0");
  Serial.println("  Dual WiFi: AchalS + Tuljai");
  Serial.println("========================================");
  Serial.print("[CONFIG] Server: "); Serial.println(SERVER_URL);
  Serial.print("[CONFIG] Device: "); Serial.println(DEVICE_ID);
  Serial.println("[CONFIG] HR/SpO2: SIMULATED (random)");
  Serial.println("[CONFIG] Temperature: REAL DS18B20");
  Serial.println("----------------------------------------");

  // Initialize I2C bus
  Wire.begin(21, 22);

  // Initialize DS18B20
  tempSensor.begin();
  int ds18Count = tempSensor.getDeviceCount();
  if (ds18Count == 0) {
    Serial.println("[DS18B20] WARNING: No sensor detected! Check GPIO4 wiring and 4.7kΩ pull-up.");
  } else {
    Serial.print("[DS18B20] Found ");
    Serial.print(ds18Count);
    Serial.println(" sensor(s) — ready");
  }

  // Initialize MAX30102 (presence check only — not used for real readings yet)
  if (!particleSensor.begin(Wire, I2C_SPEED_FAST)) {
    Serial.println("[MAX30102] Not detected — continuing without it");
    sensorFound = false;
  } else {
    Serial.println("[MAX30102] Detected — hardware present");
    particleSensor.setup();   // minimal setup for presence confirmation
    sensorFound = true;
  }

  // Connect to WiFi
  connectWiFi();

  Serial.println("----------------------------------------");
  Serial.println("[SYSTEM] Ready — sending every 3 seconds");
  Serial.println("[SYSTEM] Data labels: HR/SpO2=SIMULATED | Temp=REAL");
  Serial.println("========================================\n");
}

// ==========================================
// MAIN LOOP
// ==========================================

void loop() {

  // Auto-reconnect if WiFi drops
  if (WiFi.status() != WL_CONNECTED) {
    Serial.println("[WiFi] Connection lost — reconnecting...");
    connectedNetwork = -1;
    connectWiFi();
  }

  // --- STEP 1: Read REAL temperature from DS18B20 ---
  float temperature = readTemperature();

  // --- STEP 2: Generate SIMULATED HR and SpO2 ---
  generateRandomVitals();

  // --- STEP 3: Serial output ---
  Serial.println("\n========== MediAI VITALS ==========");
  Serial.print("WiFi   : ");
  if (connectedNetwork >= 0 && WiFi.status() == WL_CONNECTED) {
    Serial.println(NETWORKS[connectedNetwork].ssid);
  } else {
    Serial.println("Disconnected");
  }
  Serial.print("HR     : "); Serial.print(heartRate); Serial.println(" BPM  [SIMULATED]");
  Serial.print("SpO2   : "); Serial.print(spo2);      Serial.println(" %    [SIMULATED]");
  if (temperature != -999.0) {
    Serial.print("Temp   : "); Serial.print(temperature, 2); Serial.println(" °C  [REAL DS18B20]");
  } else {
    Serial.println("Temp   : ERROR — sensor disconnected or invalid");
  }
  Serial.print("MAX30102: "); Serial.println(sensorFound ? "present" : "not found");
  Serial.println("====================================");

  // --- STEP 4: Send every SEND_INTERVAL ms ---
  unsigned long now = millis();
  if (now - lastSendTime >= SEND_INTERVAL) {
    lastSendTime = now;

    if (temperature != -999.0) {
      sendVitals(temperature);
    } else {
      Serial.println("[HTTP] SKIPPED — DS18B20 error, not sending this cycle");
      Serial.println("[HTTP] Fix: check GPIO4 wiring and 4.7kΩ pull-up resistor");
    }
  }

  delay(100);
}
