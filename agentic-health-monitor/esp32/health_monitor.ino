/*
 * ============================================================
 *  MediAI – ESP32 Health Monitor v3.0
 *  Real sensor readings — no fake/random values
 *
 *  Hardware:
 *    MAX30102  SDA → GPIO 21
 *    MAX30102  SCL → GPIO 22
 *    MAX30102  VCC → 3.3V  |  GND → GND
 *    DS18B20   DAT → GPIO 4
 *    DS18B20   VCC → 3.3V  |  GND → GND
 *    DS18B20   4.7kΩ pull-up between DAT and 3.3V (required)
 *
 *  SpO2 method:
 *    R-ratio = (AC_red/DC_red) / (AC_ir/DC_ir)
 *    SpO2 ≈ 110 - 25*R   (empirical linear approximation)
 *    Result is marked "unvalidated — not medically certified"
 *
 *  Important:
 *    All readings are from real sensors.
 *    SpO2 is estimated via R-ratio; not clinically validated.
 *    Heart rate uses beat-detection on IR channel.
 *    Temperature uses DS18B20 (±0.5°C accuracy).
 *
 *  Network profiles — update with your actual values:
 *    HOME_SSID / HOME_PASS / HOME_SERVER
 *    HOTSPOT_SSID / HOTSPOT_PASS / HOTSPOT_SERVER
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
struct NetworkProfile {
  const char* ssid;
  const char* password;
  const char* serverUrl;
};

const NetworkProfile NETWORKS[] = {
  {
    "SHAMBHAVI_2",
    "9823729000",
    "http://192.168.0.232:8000/esp32/vitals"
  },
  {
    "AchalS",
    "achal789",
    "http://10.96.173.145:8000/esp32/vitals"
  },
  // Add college WiFi below when available
  // { "COLLEGE_WIFI", "COLLEGE_PASS", "http://YOUR_PC_IP:8000/esp32/vitals" },
};

const int     NETWORK_COUNT   = sizeof(NETWORKS) / sizeof(NETWORKS[0]);
const char*   DEVICE_ID       = "ESP32_ROOM_1";
const unsigned long SEND_INTERVAL_MS = 3000;

// ── Pins ──────────────────────────────────────────────────────
#define ONE_WIRE_BUS 4

// ── Sensor objects ────────────────────────────────────────────
OneWire           oneWire(ONE_WIRE_BUS);
DallasTemperature tempSensor(&oneWire);
MAX30105          particleSensor;

// ── State ─────────────────────────────────────────────────────
const char*   activeServerUrl  = nullptr;
bool          sensorFound      = false;
unsigned long lastSendTime     = 0;
unsigned long lastConnectTime  = 0;

// Beat detection
long    lastBeat       = 0;
float   beatsPerMinute = 0;
int     beatAvg        = 0;        // 0 = no valid reading yet
int     beatBuf[8]     = {0};
int     beatBufIdx     = 0;
bool    beatBufReady   = false;

// SpO2 R-ratio buffer (collect samples between beats)
#define SPO2_SAMPLES  25
long    irSamples[SPO2_SAMPLES];
long    redSamples[SPO2_SAMPLES];
int     sampleIdx     = 0;
int     spo2Estimate  = -1;        // -1 = not yet calculated
bool    spo2Valid     = false;

// Finger detection threshold
#define FINGER_THRESHOLD 30000L

// ── WiFi helpers ──────────────────────────────────────────────
bool connectWiFi() {
  if (WiFi.status() == WL_CONNECTED) return true;

  unsigned long now = millis();
  if (lastConnectTime != 0 && now - lastConnectTime < 15000) return false;
  lastConnectTime = now;

  Serial.println("\n[WiFi] Scanning for known networks...");
  WiFi.disconnect(true); delay(300);
  WiFi.mode(WIFI_OFF);   delay(300);
  WiFi.mode(WIFI_STA);   delay(300);

  for (int i = 0; i < NETWORK_COUNT; i++) {
    Serial.printf("[WiFi] Trying: %s\n", NETWORKS[i].ssid);
    WiFi.begin(NETWORKS[i].ssid, NETWORKS[i].password);

    int tries = 0;
    while (WiFi.status() != WL_CONNECTED && tries < 20) {
      delay(500); Serial.print("."); tries++;
    }

    if (WiFi.status() == WL_CONNECTED) {
      activeServerUrl = NETWORKS[i].serverUrl;
      Serial.printf("\n[WiFi] Connected to %s\n", NETWORKS[i].ssid);
      Serial.printf("[WiFi] ESP32 IP : %s\n", WiFi.localIP().toString().c_str());
      Serial.printf("[WiFi] Server   : %s\n", activeServerUrl);
      Serial.printf("[WiFi] RSSI     : %d dBm\n", WiFi.RSSI());
      return true;
    }
    Serial.println("\n[WiFi] Not found.");
    WiFi.disconnect(true); delay(300);
  }

  Serial.println("[WiFi] All networks failed. Check credentials or run ipconfig.");
  return false;
}

// ── SpO2 calculation (R-ratio method) ─────────────────────────
/*
 *  SpO2 is estimated using the red/IR AC-DC ratio method:
 *    R = (AC_red / DC_red) / (AC_ir / DC_ir)
 *    SpO2 ≈ 110 − 25 × R   (empirical approximation)
 *
 *  NOTE: This is a simplified algorithm for educational/prototype use.
 *        It is NOT clinically validated. Do not use for medical decisions.
 *        Actual medical pulse oximeters use factory-calibrated curves.
 */
int calculateSpO2() {
  if (sampleIdx < SPO2_SAMPLES) return -1;   // not enough samples yet

  // DC = mean
  long sumIR = 0, sumRed = 0;
  for (int i = 0; i < SPO2_SAMPLES; i++) { sumIR += irSamples[i]; sumRed += redSamples[i]; }
  float dcIR  = (float)sumIR  / SPO2_SAMPLES;
  float dcRed = (float)sumRed / SPO2_SAMPLES;

  if (dcIR < 1.0f || dcRed < 1.0f) return -1;

  // AC = RMS of zero-mean signal
  float sumAcIR = 0, sumAcRed = 0;
  for (int i = 0; i < SPO2_SAMPLES; i++) {
    float dIR  = (float)irSamples[i]  - dcIR;
    float dRed = (float)redSamples[i] - dcRed;
    sumAcIR  += dIR  * dIR;
    sumAcRed += dRed * dRed;
  }
  float acIR  = sqrt(sumAcIR  / SPO2_SAMPLES);
  float acRed = sqrt(sumAcRed / SPO2_SAMPLES);

  if (acIR < 1.0f || acRed < 1.0f) return -1;   // too low AC = no pulsatile signal

  float R = (acRed / dcRed) / (acIR / dcIR);

  // Empirical linear approximation (110 − 25R)
  // Valid range: R between 0.4 and 1.0 → SpO2 between 85% and 98%
  int spo2 = (int)(110.0f - 25.0f * R);
  if (spo2 < 70)  spo2 = 70;    // clamp to physiological floor
  if (spo2 > 100) spo2 = 100;

  Serial.printf("[SpO2] R=%.3f → SpO2=%d%% (unvalidated estimate)\n", R, spo2);
  return spo2;
}

// ── HTTP POST to backend ──────────────────────────────────────
void sendVitals(float temperature, bool tempValid,
                int heartRate,   bool hrValid,
                int spo2,        bool spo2Valid,
                bool fingerDetected) {

  if (WiFi.status() != WL_CONNECTED || activeServerUrl == nullptr) {
    Serial.println("[HTTP] No connection — skipping");
    return;
  }

  HTTPClient http;
  http.begin(activeServerUrl);
  http.addHeader("Content-Type", "application/json");
  http.setTimeout(5000);

  JsonDocument doc;

  // Only include readings that are valid
  if (hrValid && heartRate > 0)         doc["heartRate"]      = heartRate;
  if (spo2Valid && spo2 >= 70)          doc["spo2"]           = spo2;
  if (tempValid && temperature > -100)  doc["temperature"]    = temperature;

  doc["deviceId"]       = DEVICE_ID;
  doc["fingerDetected"] = fingerDetected;
  doc["spo2Valid"]      = spo2Valid;
  doc["tempValid"]      = tempValid;

  String body;
  serializeJson(doc, body);

  Serial.printf("[HTTP] POST → %s\n", body.c_str());
  int code = http.POST(body);

  if (code == 200) {
    Serial.println("[HTTP] 200 OK — data accepted by MediAI backend");
  } else if (code > 0) {
    Serial.printf("[HTTP] Response code: %d  (tip: run ipconfig and update server IP)\n", code);
  } else {
    Serial.printf("[HTTP] Error: %s\n", http.errorToString(code).c_str());
  }

  http.end();
}

// ─────────────────────────────────────────────────────────────
void setup() {
  Serial.begin(115200);
  delay(1000);

  Serial.println("\n============================================");
  Serial.println("   MediAI – ESP32 Health Monitor v3.0");
  Serial.println("   Real sensor readings only");
  Serial.println("============================================");

  Wire.begin(21, 22);

  // ── DS18B20 ───────────────────────────────────────────────
  tempSensor.begin();
  int deviceCount = tempSensor.getDeviceCount();
  Serial.printf("[DS18B20] Found %d device(s)\n", deviceCount);
  if (deviceCount == 0) {
    Serial.println("[DS18B20] WARNING: No sensor found — check wiring and 4.7kΩ pull-up");
  }

  // ── MAX30102 ──────────────────────────────────────────────
  if (!particleSensor.begin(Wire, I2C_SPEED_FAST)) {
    Serial.println("[MAX30102] NOT FOUND — check SDA=21 SCL=22 and 3.3V power");
    sensorFound = false;
  } else {
    Serial.println("[MAX30102] Sensor detected");
    /*
     * Setup for SpO2 measurement:
     *   - Enable both RED and IR LEDs
     *   - sampleAverage=4, ledMode=2 (RED+IR), sampleRate=100, pulseWidth=411, adcRange=4096
     *   - Higher LED amplitude for better perfusion index
     */
    particleSensor.setup(
      /*ledBrightness=*/ 60,
      /*sampleAverage=*/ 4,
      /*ledMode=*/       2,       // 2 = RED + IR (required for SpO2)
      /*sampleRate=*/    100,
      /*pulseWidth=*/    411,
      /*adcRange=*/      4096
    );
    particleSensor.setPulseAmplitudeRed(0x2F);
    particleSensor.setPulseAmplitudeIR(0x2F);
    sensorFound = true;
    Serial.println("[MAX30102] Configured: RED+IR mode, 100 Hz, 4096 ADC range");
    Serial.println("[MAX30102] Place index finger firmly on sensor");
  }

  connectWiFi();

  Serial.println("--------------------------------------------");
  Serial.println("[SYSTEM] Ready — sending every 3 seconds");
  Serial.println("[SYSTEM] SpO2 readings are ESTIMATES — not clinically validated");
  Serial.println("============================================\n");
}

// ─────────────────────────────────────────────────────────────
void loop() {

  // WiFi watchdog
  if (WiFi.status() != WL_CONNECTED) {
    Serial.println("[WiFi] Connection lost — reconnecting...");
    connectWiFi();
  }

  // ── Temperature ───────────────────────────────────────────
  tempSensor.requestTemperatures();
  float temp = tempSensor.getTempCByIndex(0);
  bool  tempValid = (temp > -100.0f && temp != 85.0f);  // 85°C = DS18B20 error code

  if (!tempValid) {
    Serial.println("[DS18B20] Invalid reading — check wiring");
  }

  // ── MAX30102 ──────────────────────────────────────────────
  bool fingerDetected = false;
  bool hrValid        = false;
  bool spValid        = false;
  int  hrReading      = 0;
  int  spo2Reading    = -1;

  if (sensorFound) {
    long irValue  = particleSensor.getIR();
    long redValue = particleSensor.getRed();

    fingerDetected = (irValue > FINGER_THRESHOLD);

    if (fingerDetected) {
      // ── Heart rate ───────────────────────────────────────
      if (checkForBeat(irValue)) {
        long delta = millis() - lastBeat;
        lastBeat   = millis();
        float bpm  = 60.0f / (delta / 1000.0f);

        // Physiological range check
        if (bpm >= 30 && bpm <= 220) {
          beatBuf[beatBufIdx % 8] = (int)bpm;
          beatBufIdx++;
          if (beatBufIdx >= 8) beatBufReady = true;

          if (beatBufReady) {
            long sum = 0;
            for (int i = 0; i < 8; i++) sum += beatBuf[i];
            beatAvg = (int)(sum / 8);
            hrValid = true;
          }
        }
      }

      // ── SpO2 sample collection ───────────────────────────
      irSamples[sampleIdx % SPO2_SAMPLES]  = irValue;
      redSamples[sampleIdx % SPO2_SAMPLES] = redValue;
      sampleIdx++;

      if (sampleIdx >= SPO2_SAMPLES) {
        int est = calculateSpO2();
        if (est >= 70 && est <= 100) {
          spo2Estimate = est;
          spo2Valid    = true;
          spValid      = true;
          spo2Reading  = spo2Estimate;
        }
        sampleIdx = 0;   // reset buffer for next calculation cycle
      }

      hrReading = beatAvg;

    } else {
      // No finger — reset everything
      beatBufIdx   = 0;
      beatBufReady = false;
      beatAvg      = 0;
      sampleIdx    = 0;
      spo2Estimate = -1;
      spo2Valid    = false;
      Serial.println("[MAX30102] No finger detected — waiting...");
    }

    Serial.printf("[VITALS] HR:%s | SpO2:%s | Temp:%s | Finger:%s | WiFi:%s\n",
      hrValid   ? String(hrReading).c_str()                         : "N/A",
      spValid   ? (String(spo2Reading) + "%(est)").c_str()          : "N/A",
      tempValid ? (String(temp, 1) + "C").c_str()                   : "N/A",
      fingerDetected ? "YES" : "NO",
      WiFi.status() == WL_CONNECTED ? "OK" : "OFFLINE"
    );
  }

  // ── Send every SEND_INTERVAL_MS ───────────────────────────
  unsigned long now = millis();
  if (now - lastSendTime >= SEND_INTERVAL_MS) {
    lastSendTime = now;
    sendVitals(temp, tempValid, hrReading, hrValid, spo2Reading, spValid, fingerDetected);
  }

  delay(10);   // yield, do not use delay(100) — slows sample collection
}
