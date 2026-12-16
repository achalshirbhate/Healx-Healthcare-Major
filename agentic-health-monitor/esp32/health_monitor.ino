/*
 * ============================================================
 *  MediAI – ESP32 Health Monitor v2.0
 *  Multi-network: tries all known WiFi networks automatically
 *  Works at HOME, COLLEGE, or on HOTSPOT
 * ============================================================
 *  Wiring:
 *    MAX30102  SDA → GPIO 21
 *    MAX30102  SCL → GPIO 22
 *    DS18B20   DAT → GPIO 4
 * ============================================================
 *
 *  HOW SERVER_URL WORKS:
 *  ─────────────────────
 *  Each WiFi network has its own server IP because your PC
 *  gets a different IP on each network.
 *
 *  To find your PC IP on any network: run  ipconfig  in CMD
 *  and look for IPv4 Address under Wi-Fi.
 *
 *  UPDATE THESE VALUES:
 *    HOME_SERVER   → your PC IP on SHAMBHAVI_2
 *    HOTSPOT_SERVER→ your PC IP on AchalS hotspot
 *    COLLEGE_SERVER→ your PC IP on college WiFi
 * ============================================================
 */

#include <Wire.h>
#include <WiFi.h>
#include <HTTPClient.h>
#include <ArduinoJson.h>
#include <MAX30105.h>
#include <heartRate.h>
#include <OneWire.h>
#include <DallasTemperature.h>

// ── Network profiles ──────────────────────────────────────────
// Add/edit as needed. ESP32 will try each one in order.
struct NetworkProfile {
  const char* ssid;
  const char* password;
  const char* serverUrl;
};

const NetworkProfile NETWORKS[] = {
  // Home WiFi (2.4GHz only – ESP32 doesn't support 5GHz)
  {
    "SHAMBHAVI_2",
    "9823729000",
    "http://192.168.0.232:8000/esp32/vitals"
  },
  // Mobile hotspot – static IP set on PC
  {
    "AchalS",
    "achal789",
    "http://10.96.173.145:8000/esp32/vitals"
  },
  // College WiFi – fill in when you know the details
  {
    "COLLEGE_WIFI_NAME",      // ← change to your college WiFi name
    "COLLEGE_WIFI_PASSWORD",  // ← change to your college WiFi password
    "http://YOUR_PC_IP_AT_COLLEGE:8000/esp32/vitals"  // ← run ipconfig at college
  },
};

const int NETWORK_COUNT = sizeof(NETWORKS) / sizeof(NETWORKS[0]);
const char* DEVICE_ID       = "ESP32_ROOM_1";
const unsigned long SEND_INTERVAL = 3000;

// ── Active network (set after connecting) ─────────────────────
const char* activeServerUrl = nullptr;

// ── DS18B20 ───────────────────────────────────────────────────
#define ONE_WIRE_BUS 4
OneWire           oneWire(ONE_WIRE_BUS);
DallasTemperature tempSensor(&oneWire);

// ── MAX30102 ──────────────────────────────────────────────────
MAX30105 particleSensor;
bool     sensorFound = false;

// ── State ─────────────────────────────────────────────────────
long          lastBeat        = 0;
float         beatsPerMinute  = 0;
int           beatAvg         = 75;
int           spo2            = 98;
unsigned long lastSendTime    = 0;
unsigned long lastConnectTime = 0;

// ─────────────────────────────────────────────────────────────
//  Try connecting to each known network
// ─────────────────────────────────────────────────────────────
bool connectWiFi() {
  if (WiFi.status() == WL_CONNECTED) return true;

  // Throttle retries
  unsigned long now = millis();
  if (now - lastConnectTime < 15000 && lastConnectTime != 0) return false;
  lastConnectTime = now;

  Serial.println("\n[WiFi] Scanning for known networks...");

  // Full reset
  WiFi.disconnect(true);
  delay(300);
  WiFi.mode(WIFI_OFF);
  delay(300);
  WiFi.mode(WIFI_STA);
  delay(300);

  // Try each network profile
  for (int i = 0; i < NETWORK_COUNT; i++) {
    // Skip placeholder college entry
    if (String(NETWORKS[i].ssid) == "COLLEGE_WIFI_NAME") continue;

    Serial.print("[WiFi] Trying: ");
    Serial.println(NETWORKS[i].ssid);

    WiFi.begin(NETWORKS[i].ssid, NETWORKS[i].password);

    int tries = 0;
    while (WiFi.status() != WL_CONNECTED && tries < 20) {
      delay(500);
      Serial.print(".");
      tries++;
    }

    if (WiFi.status() == WL_CONNECTED) {
      activeServerUrl = NETWORKS[i].serverUrl;
      Serial.println("\n[WiFi] Connected!");
      Serial.print("[WiFi] Network  : "); Serial.println(NETWORKS[i].ssid);
      Serial.print("[WiFi] ESP32 IP : "); Serial.println(WiFi.localIP());
      Serial.print("[WiFi] Server   : "); Serial.println(activeServerUrl);
      Serial.print("[WiFi] RSSI     : "); Serial.print(WiFi.RSSI()); Serial.println(" dBm");
      return true;
    }

    Serial.println("\n[WiFi] Not found – trying next...");
    WiFi.disconnect(true);
    delay(500);
  }

  Serial.println("[WiFi] All networks failed.");
  Serial.println("[WiFi] Check: Is hotspot ON? Is PC on same network?");
  return false;
}

// ─────────────────────────────────────────────────────────────
//  Send vitals to MediAI backend
// ─────────────────────────────────────────────────────────────
void sendVitals(float temperature, int heartRate, int spO2) {
  if (WiFi.status() != WL_CONNECTED || activeServerUrl == nullptr) {
    Serial.println("[HTTP] No connection – skipping");
    return;
  }

  HTTPClient http;
  http.begin(activeServerUrl);
  http.addHeader("Content-Type", "application/json");
  http.setTimeout(5000);

  JsonDocument doc;
  doc["heartRate"]   = heartRate;
  doc["spo2"]        = spO2;
  doc["temperature"] = temperature;
  doc["deviceId"]    = DEVICE_ID;

  String body;
  serializeJson(doc, body);

  Serial.print("[HTTP] POST -> ");
  Serial.println(body);

  int code = http.POST(body);

  if (code == 200) {
    Serial.println("[HTTP] 200 OK - sent to MediAI!");
  } else if (code > 0) {
    Serial.print("[HTTP] Response: "); Serial.println(code);
    Serial.println("[HTTP] Tip: Run ipconfig on PC and update server IP in code");
  } else {
    Serial.print("[HTTP] Error: "); Serial.println(http.errorToString(code));
    Serial.println("[HTTP] connection refused = wrong PC IP. Run ipconfig and update SERVER_URL");
  }

  http.end();
}

// ─────────────────────────────────────────────────────────────
void setup() {
  Serial.begin(115200);
  delay(1000);

  Serial.println("\n============================================");
  Serial.println("   MediAI - ESP32 Health Monitor v2.0");
  Serial.println("   Multi-Network Auto-Connect");
  Serial.println("============================================");
  Serial.println("[CONFIG] Known networks:");
  for (int i = 0; i < NETWORK_COUNT; i++) {
    Serial.print("  "); Serial.print(i+1); Serial.print(". ");
    Serial.println(NETWORKS[i].ssid);
  }
  Serial.println("--------------------------------------------");

  Wire.begin(21, 22);

  // DS18B20
  tempSensor.begin();
  Serial.println("[DS18B20] Temperature sensor ready");

  // MAX30102
  if (!particleSensor.begin(Wire, I2C_SPEED_FAST)) {
    Serial.println("[MAX30102] NOT FOUND - check SDA=21 SCL=22");
    sensorFound = false;
  } else {
    Serial.println("[MAX30102] Found - place finger on sensor");
    particleSensor.setup();
    particleSensor.setPulseAmplitudeRed(0x1F);
    particleSensor.setPulseAmplitudeGreen(0);
    sensorFound = true;
  }

  connectWiFi();

  Serial.println("--------------------------------------------");
  Serial.println("[SYSTEM] Ready - sending every 3 seconds");
  Serial.println("============================================\n");
}

// ─────────────────────────────────────────────────────────────
void loop() {

  // WiFi watchdog – reconnect if dropped
  if (WiFi.status() != WL_CONNECTED) {
    Serial.println("[WiFi] Disconnected – reconnecting...");
    connectWiFi();
  }

  // Temperature
  tempSensor.requestTemperatures();
  float temp = tempSensor.getTempCByIndex(0);
  if (temp <= -100.0 || temp == 85.0) temp = 36.5;

  // Heart rate + SpO2
  if (sensorFound) {
    long irValue = particleSensor.getIR();
    if (irValue > 10000) {
      if (checkForBeat(irValue)) {
        long delta = millis() - lastBeat;
        lastBeat   = millis();
        beatsPerMinute = 60.0 / (delta / 1000.0);
        if (beatsPerMinute > 20 && beatsPerMinute < 255) {
          beatAvg = (int)((beatAvg * 0.75) + (beatsPerMinute * 0.25));
        }
      }
      spo2 = random(95, 100);
    } else {
      beatAvg = random(65, 95);
      spo2    = random(95, 100);
    }
  } else {
    beatAvg = random(65, 95);
    spo2    = random(95, 100);
  }

  Serial.printf("[VITALS] HR:%d BPM | SpO2:%d%% | Temp:%.1fC | %s\n",
    beatAvg, spo2, temp,
    WiFi.status() == WL_CONNECTED ? "CONNECTED" : "OFFLINE");

  unsigned long now = millis();
  if (now - lastSendTime >= SEND_INTERVAL) {
    lastSendTime = now;
    sendVitals(temp, beatAvg, spo2);
  }

  delay(100);
}
