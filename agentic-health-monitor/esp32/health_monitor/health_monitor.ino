
/*
============================================================
  PROJECT : MediAI - ESP32 Health Monitoring System
  BOARD   : ESP32 Dev Module

  SENSORS:
  MAX30102 : SDA GPIO 21, SCL GPIO 22
  DS18B20  : DATA GPIO 4

  DATA:
  Temperature       = REAL DS18B20 reading
  Heart Rate        = SIMULATED
  SpO2              = SIMULATED

  SERVER:
  http://192.168.2.113:8000/esp32/vitals
============================================================
*/

#include <WiFi.h>
#include <HTTPClient.h>
#include <Wire.h>
#include <MAX30105.h>
#include <OneWire.h>
#include <DallasTemperature.h>
#include <ArduinoJson.h>

// ==========================================================
// 1. WIFI CONFIGURATION
// ==========================================================

struct NetworkProfile {
  const char* ssid;
  const char* password;
};

NetworkProfile NETWORKS[] = {
  {"AchalS", "achal789"},
  {"Tuljai-02", "Samsung@1996"},
  {"Tuljai", "Samsung@1996"}
};

const int NETWORK_COUNT =
  sizeof(NETWORKS) / sizeof(NETWORKS[0]);

// ==========================================================
// 2. BACKEND CONFIGURATION
// ==========================================================

const char* SERVER_URL =
  "http://10.50.19.145:8000/esp32/vitals";

const char* DEVICE_ID = "ESP32_ROOM_1";

// ==========================================================
// 3. SENSOR CONFIGURATION
// ==========================================================

#define SDA_PIN 21
#define SCL_PIN 22
#define ONE_WIRE_BUS 4

MAX30105 particleSensor;

OneWire oneWire(ONE_WIRE_BUS);
DallasTemperature temperatureSensor(&oneWire);

bool sensorFound = false;

// ==========================================================
// 4. VITAL VARIABLES
// ==========================================================

int heartRate = 0;
int spo2 = 0;

float temperature = -999.0;

const unsigned long SEND_INTERVAL = 3000;
unsigned long lastSendTime = 0;

// ==========================================================
// 5. WIFI CONNECTION
// ==========================================================

bool connectWiFi() {

  Serial.println();
  Serial.println("[WiFi] Connecting to available network...");

  for (int i = 0; i < NETWORK_COUNT; i++) {

    Serial.print("[WiFi] Trying: ");
    Serial.println(NETWORKS[i].ssid);

    WiFi.disconnect(true);
    delay(500);

    WiFi.begin(
      NETWORKS[i].ssid,
      NETWORKS[i].password
    );

    unsigned long startTime = millis();

    while (WiFi.status() != WL_CONNECTED &&
           millis() - startTime < 12000) {

      delay(500);
      Serial.print(".");
    }

    if (WiFi.status() == WL_CONNECTED) {

      Serial.println();
      Serial.println("[WiFi] Connected successfully!");

      Serial.print("[WiFi] Network: ");
      Serial.println(WiFi.SSID());

      Serial.print("[WiFi] ESP32 IP: ");
      Serial.println(WiFi.localIP());

      return true;
    }

    Serial.println();
    Serial.println("[WiFi] Connection failed.");
  }

  Serial.println("[WiFi] All networks unavailable.");
  return false;
}

// ==========================================================
// 6. MAX30102 INITIALIZATION
// ==========================================================

void initializeMAX30102() {

  Serial.println();
  Serial.println("[SENSOR] Initializing MAX30102...");

  Wire.begin(SDA_PIN, SCL_PIN);

  if (particleSensor.begin(
        Wire,
        I2C_SPEED_STANDARD
      )) {

    sensorFound = true;

    particleSensor.setup();

    particleSensor.setPulseAmplitudeRed(0x1F);
    particleSensor.setPulseAmplitudeIR(0x1F);

    Serial.println("[SENSOR] MAX30102 detected.");

  } else {

    sensorFound = false;

    Serial.println("[SENSOR] MAX30102 not detected.");
    Serial.println("[SENSOR] HR and SpO2 will remain simulated.");
  }
}

// ==========================================================
// 7. DS18B20 INITIALIZATION
// ==========================================================

void initializeTemperatureSensor() {

  Serial.println();
  Serial.println("[SENSOR] Initializing DS18B20...");

  temperatureSensor.begin();

  if (temperatureSensor.getDeviceCount() > 0) {

    Serial.println("[SENSOR] DS18B20 detected.");

  } else {

    Serial.println("[SENSOR] DS18B20 not detected.");
  }
}

// ==========================================================
// 8. READ TEMPERATURE - REAL SENSOR
// ==========================================================

void readTemperature() {

  temperatureSensor.requestTemperatures();

  float reading =
    temperatureSensor.getTempCByIndex(0);

  if (reading != DEVICE_DISCONNECTED_C &&
      reading >= -55.0 &&
      reading <= 125.0) {

    temperature = reading;

  } else {

    temperature = -999.0;

    Serial.println(
      "[SENSOR] DS18B20 reading invalid!"
    );
  }
}

// ==========================================================
// 9. GENERATE TEST VITALS
// ==========================================================

void generateSimulatedVitals() {

  // These values are simulated for software testing.
  heartRate = random(65, 101);
  spo2 = random(95, 101);
}

// ==========================================================
// 10. DISPLAY VITALS
// ==========================================================

void displayVitals() {

  Serial.println();
  Serial.println("========== MediAI VITALS ==========");

  Serial.print("WiFi   : ");
  Serial.println(WiFi.SSID());

  Serial.print("HR     : ");
  Serial.print(heartRate);
  Serial.println(" BPM");

  Serial.print("SpO2   : ");
  Serial.print(spo2);
  Serial.println(" %");

  Serial.print("Temp   : ");

  if (temperature != -999.0) {

    Serial.print(temperature, 2);
    Serial.println(" °C");

  } else {

    Serial.println("Sensor disconnected!");
  }

  Serial.println("====================================");
}

// ==========================================================
// 11. SEND VITALS TO FASTAPI BACKEND
// ==========================================================

void sendVitals() {

  if (WiFi.status() != WL_CONNECTED) {

    Serial.println("[HTTP] ✗ WiFi disconnected");
    return;
  }

  StaticJsonDocument<256> doc;

  doc["heartRate"] = heartRate;
  doc["spo2"] = spo2;

  if (temperature != -999.0) {
    doc["temperature"] = temperature;
  }

  doc["deviceId"] = DEVICE_ID;
  doc["source"] = "simulated";
  doc["fingerDetected"] = false;
  doc["tempValid"] = (temperature != -999.0);

  String jsonPayload;

  serializeJson(doc, jsonPayload);

  Serial.println("[HTTP] POST → " + jsonPayload);

  HTTPClient http;

  http.begin(SERVER_URL);

  http.addHeader(
    "Content-Type",
    "application/json"
  );

  http.setTimeout(5000);

  int httpResponseCode = http.POST(jsonPayload);

  if (httpResponseCode >= 200 &&
      httpResponseCode < 300) {

    Serial.println("[HTTP] ✓ Sent successfully");

  } else {

    Serial.print("[HTTP] ✗ Failed. HTTP Code: ");
    Serial.println(httpResponseCode);

    if (httpResponseCode > 0) {

      String response = http.getString();

      Serial.print("[HTTP] Response: ");
      Serial.println(response);

    } else {

      Serial.println(
        "[HTTP] Check backend IP, WiFi and firewall."
      );
    }
  }

  http.end();
}

// ==========================================================
// 12. SETUP
// ==========================================================

void setup() {

  Serial.begin(115200);

  delay(1000);

  Serial.println();
  Serial.println("====================================");
  Serial.println("       MediAI ESP32 HEALTH MONITOR");
  Serial.println("====================================");

  randomSeed(micros());

  // Initialize sensors
  initializeMAX30102();

  initializeTemperatureSensor();

  // Connect WiFi
  connectWiFi();

  Serial.println();
  Serial.println("[SYSTEM] MediAI initialization complete.");
  Serial.println("[SYSTEM] Starting vitals monitoring...");
}

// ==========================================================
// 13. MAIN LOOP
// ==========================================================

void loop() {

  // Retry WiFi connection if disconnected
  if (WiFi.status() != WL_CONNECTED) {

    Serial.println("[WiFi] Reconnecting...");

    connectWiFi();

    if (WiFi.status() != WL_CONNECTED) {
      delay(5000);
      return;
    }
  }

  // Send readings every 3 seconds
  if (millis() - lastSendTime >= SEND_INTERVAL) {

    lastSendTime = millis();

    // Real temperature
    readTemperature();

    // Simulated HR and SpO2
    generateSimulatedVitals();

    // Display readings
    displayVitals();

    // Send readings to backend
    sendVitals();
  }
}
