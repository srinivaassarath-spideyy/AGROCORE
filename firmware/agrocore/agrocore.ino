#include <WiFi.h>
#include <HTTPClient.h>
#include <DHT.h>
#include "secrets.h"

// ============================================================
//                 🌱 AGROCORE ECU
//       AUTONOMOUS AGRICULTURAL INTELLIGENCE
// ============================================================

// ========================= WIFI ==============================






// ========================= PINS ==============================

#define PUMP_RELAY 25

#define SOIL1_PIN 34
#define SOIL2_PIN 35

#define RAIN_PIN 33

#define DHT_PIN 27
#define DHT_TYPE DHT11

#define TRIG_PIN 26
#define ECHO_PIN 32

// ========================= DHT ===============================

DHT dht(DHT_PIN, DHT_TYPE);

// ========================= CALIBRATION ========================

// Soil Zone 1
const int SOIL1_DRY = 3459;
const int SOIL1_WET = 1237;

// Soil Zone 2
const int SOIL2_DRY = 3461;
const int SOIL2_WET = 1261;

// Rain sensor
const int RAIN_DRY = 4095;
const int RAIN_WET = 1200;

// Tank ultrasonic calibration
//
// Sensor distance when tank is EMPTY
const float EMPTY_DISTANCE = 12.0;

// Sensor distance when tank is FULL
const float FULL_DISTANCE = 2.0;

// ========================= THRESHOLDS =========================

const float DRY_THRESHOLD = 30.0;
const float WET_THRESHOLD = 50.0;

const float RAIN_THRESHOLD = 20.0;

const float LOW_WATER_THRESHOLD = 20.0;

// ========================= VARIABLES ==========================

float soil1Moisture = 0;
float soil2Moisture = 0;

float rainPercentage = 0;

float temperature = 0;
float humidity = 0;

float tankDistance = -1;
float tankLevel = -1;

bool pumpState = false;

bool tankSensorValid = false;

String decisionText = "SYSTEM STARTING";
String actionText = "INITIALIZING";

// ========================= TIMERS =============================

unsigned long lastTelemetry = 0;
unsigned long lastSensorRead = 0;
unsigned long lastDHTRead = 0;
unsigned long lastWiFiAttempt = 0;

const unsigned long TELEMETRY_INTERVAL = 3000;
const unsigned long SENSOR_INTERVAL = 1000;
const unsigned long DHT_INTERVAL = 2500;
const unsigned long WIFI_RETRY_INTERVAL = 10000;


// ============================================================
//                    SOIL CALCULATION
// ============================================================

float calculateMoisture(
  int raw,
  int dryValue,
  int wetValue
) {

  float moisture =
    ((float)(dryValue - raw) /
    (dryValue - wetValue)) * 100.0;

  moisture = constrain(moisture, 0, 100);

  return moisture;
}


// ============================================================
//                    RAIN CALCULATION
// ============================================================

float calculateRain(int raw) {

  float rain =
    ((float)(RAIN_DRY - raw) /
    (RAIN_DRY - RAIN_WET)) * 100.0;

  rain = constrain(rain, 0, 100);

  return rain;
}


// ============================================================
//                    TANK LEVEL
// ============================================================

float calculateTankLevel(float distance) {

  if (distance <= 0) {
    return -1;
  }

  float level =
    ((EMPTY_DISTANCE - distance) /
    (EMPTY_DISTANCE - FULL_DISTANCE)) * 100.0;

  level = constrain(level, 0, 100);

  return level;
}


// ============================================================
//                  ULTRASONIC SENSOR
// ============================================================

float readTankDistance() {

  digitalWrite(TRIG_PIN, LOW);
  delayMicroseconds(2);

  digitalWrite(TRIG_PIN, HIGH);
  delayMicroseconds(10);

  digitalWrite(TRIG_PIN, LOW);

  unsigned long duration =
    pulseIn(ECHO_PIN, HIGH, 30000);

  if (duration == 0) {

    return -1;
  }

  float distance =
    duration * 0.0343 / 2.0;

  return distance;
}


// ============================================================
//                       PUMP ON
// ============================================================

void pumpON() {

  if (!pumpState) {

    digitalWrite(PUMP_RELAY, LOW);

    pumpState = true;

    Serial.println("💧 PUMP → ON");
  }
}


// ============================================================
//                      PUMP OFF
// ============================================================

void pumpOFF() {

  if (pumpState) {

    digitalWrite(PUMP_RELAY, HIGH);

    pumpState = false;

    Serial.println("🛑 PUMP → OFF");
  }
}


// ============================================================
//                      READ DHT11
// ============================================================

void readDHT() {

  float newTemperature =
    dht.readTemperature();

  float newHumidity =
    dht.readHumidity();

  Serial.println();
  Serial.println("🌡️ DHT11 SENSOR");
  Serial.println(
    "------------------------------------------------------------"
  );

  Serial.print("DHT RAW TEMP     : ");
  Serial.println(newTemperature);

  Serial.print("DHT RAW HUMIDITY : ");
  Serial.println(newHumidity);

  if (
    !isnan(newTemperature) &&
    !isnan(newHumidity)
  ) {

    temperature = newTemperature;
    humidity = newHumidity;

    Serial.println(
      "DHT STATUS       : ✅ VALID"
    );

  } else {

    Serial.println(
      "DHT STATUS       : ⚠️ READ FAILED — KEEPING LAST VALUE"
    );
  }
}


// ============================================================
//                      READ ALL SENSORS
// ============================================================

void readSensors() {

  // ==========================================================
  // SOIL ZONE 1
  // ==========================================================

  int soil1Raw =
    analogRead(SOIL1_PIN);

  // ==========================================================
  // SOIL ZONE 2
  // ==========================================================

  int soil2Raw =
    analogRead(SOIL2_PIN);

  soil1Moisture =
    calculateMoisture(
      soil1Raw,
      SOIL1_DRY,
      SOIL1_WET
    );

  soil2Moisture =
    calculateMoisture(
      soil2Raw,
      SOIL2_DRY,
      SOIL2_WET
    );


  // ==========================================================
  // RAIN
  // ==========================================================

  int rainRaw =
    analogRead(RAIN_PIN);

  rainPercentage =
    calculateRain(rainRaw);


  // ==========================================================
  // TANK
  // ==========================================================

  float newDistance =
    readTankDistance();

  if (newDistance > 0) {

    tankDistance = newDistance;

    tankLevel =
      calculateTankLevel(
        tankDistance
      );

    tankSensorValid = true;

  } else {

    // IMPORTANT:
    // Do NOT replace the last valid reading with 0.

    tankSensorValid = false;
  }
}


// ============================================================
//                    DECISION ENGINE
// ============================================================

void runDecisionEngine() {

  bool soilDry =
    (
      soil1Moisture < DRY_THRESHOLD ||
      soil2Moisture < DRY_THRESHOLD
    );


  bool bothZonesWet =
    (
      soil1Moisture > WET_THRESHOLD &&
      soil2Moisture > WET_THRESHOLD
    );


  bool rainDetected =
    rainPercentage > RAIN_THRESHOLD;


  // ==========================================================
  // SAFETY 1 — TANK SENSOR FAILURE
  // ==========================================================

  if (!tankSensorValid) {

    pumpOFF();

    decisionText =
      "TANK SENSOR ERROR";

    actionText =
      "IRRIGATION BLOCKED";

    return;
  }


  // ==========================================================
  // SAFETY 2 — LOW WATER
  // ==========================================================

  bool lowWater =
    tankLevel < LOW_WATER_THRESHOLD;


  if (lowWater) {

    pumpOFF();

    decisionText =
      "LOW WATER LEVEL";

    actionText =
      "PUMP LOCKED";

    return;
  }


  // ==========================================================
  // RAIN PROTECTION
  // ==========================================================

  if (rainDetected) {

    pumpOFF();

    decisionText =
      "RAIN DETECTED";

    actionText =
      "IRRIGATION PAUSED";

    return;
  }


  // ==========================================================
  // IRRIGATION START
  // ==========================================================

  if (soilDry) {

    pumpON();

    decisionText =
      "SOIL DRY + WATER AVAILABLE";

    actionText =
      "IRRIGATION STARTED";

    return;
  }


  // ==========================================================
  // IRRIGATION STOP
  // ==========================================================

  if (bothZonesWet) {

    pumpOFF();

    decisionText =
      "SOIL MOISTURE OPTIMAL";

    actionText =
      "IRRIGATION STOPPED";

    return;
  }


  // ==========================================================
  // DEFAULT
  // ==========================================================

  pumpOFF();

  decisionText =
    "SYSTEM MONITORING";

  actionText =
    "NO ACTION REQUIRED";
}


// ============================================================
//                    SERIAL DASHBOARD
// ============================================================

void printDashboard() {

  Serial.println();
  Serial.println();
  Serial.println(
    "============================================================"
  );

  Serial.println(
    "                    🌱 AGROCORE ECU"
  );

  Serial.println(
    "       AUTONOMOUS AGRICULTURAL INTELLIGENCE"
  );

  Serial.println(
    "============================================================"
  );


  // ==========================================================
  // SENSOR FUSION
  // ==========================================================

  Serial.println();
  Serial.println("🌱 SENSOR FUSION");

  Serial.println(
    "------------------------------------------------------------"
  );

  Serial.print("ZONE 1 MOISTURE : ");
  Serial.print(soil1Moisture, 1);
  Serial.println(" %");

  Serial.print("ZONE 2 MOISTURE : ");
  Serial.print(soil2Moisture, 1);
  Serial.println(" %");

  Serial.print("RAIN           : ");
  Serial.print(rainPercentage, 1);
  Serial.println(" %");

  Serial.print("TEMPERATURE    : ");
  Serial.print(temperature, 1);
  Serial.println(" °C");

  Serial.print("HUMIDITY       : ");
  Serial.print(humidity, 1);
  Serial.println(" %");


  // ==========================================================
  // TANK
  // ==========================================================

  Serial.println();
  Serial.println("💧 WATER RESERVOIR");

  Serial.println(
    "------------------------------------------------------------"
  );

  if (tankSensorValid) {

    Serial.print("TANK DISTANCE  : ");
    Serial.print(tankDistance, 2);
    Serial.println(" cm");

    Serial.print("TANK LEVEL     : ");
    Serial.print(tankLevel, 1);
    Serial.println(" %");

  } else {

    Serial.println(
      "TANK DISTANCE  : ❌ SENSOR ERROR"
    );

    Serial.println(
      "TANK LEVEL     : ❌ UNKNOWN"
    );
  }


  // ==========================================================
  // PUMP
  // ==========================================================

  Serial.println();
  Serial.println("🚰 ACTUATOR");

  Serial.println(
    "------------------------------------------------------------"
  );

  Serial.print("PUMP STATUS    : ");

  if (pumpState) {

    Serial.println("💧 ON");

  } else {

    Serial.println("🛑 OFF");
  }


  // ==========================================================
  // DECISION ENGINE
  // ==========================================================

  Serial.println();
  Serial.println("🧠 DECISION ENGINE");

  Serial.println(
    "------------------------------------------------------------"
  );

  Serial.print("SOIL DRY      : ");

  if (
    soil1Moisture < DRY_THRESHOLD ||
    soil2Moisture < DRY_THRESHOLD
  ) {

    Serial.println("YES");

  } else {

    Serial.println("NO");
  }


  Serial.print("RAIN DETECTED : ");

  if (rainPercentage > RAIN_THRESHOLD) {

    Serial.println("YES");

  } else {

    Serial.println("NO");
  }


  Serial.print("TANK SAFE     : ");

  if (
    tankSensorValid &&
    tankLevel >= LOW_WATER_THRESHOLD
  ) {

    Serial.println("YES");

  } else {

    Serial.println("NO");
  }


  Serial.print("DECISION      : ");
  Serial.println(decisionText);

  Serial.print("ACTION        : ");
  Serial.println(actionText);

  Serial.print("FINAL ACTION  : ");

  if (pumpState) {

    Serial.println(
      "💧 IRRIGATION ACTIVE"
    );

  } else {

    Serial.println(
      "🛑 IRRIGATION INACTIVE"
    );
  }


  Serial.println(
    "============================================================"
  );
}


// ============================================================
//                       WIFI
// ============================================================

void connectWiFi() {

  if (WiFi.status() == WL_CONNECTED) {

    return;
  }

  Serial.println();
  Serial.println(
    "📡 Connecting to AGROCORE Wi-Fi..."
  );

  WiFi.disconnect(true);
  delay(300);

  WiFi.begin(
    ssid,
    password
  );

  unsigned long startAttempt =
    millis();

  while (
    WiFi.status() != WL_CONNECTED &&
    millis() - startAttempt < 10000
  ) {

    delay(500);

    Serial.print(".");
  }

  Serial.println();

  if (WiFi.status() == WL_CONNECTED) {

    Serial.println(
      "✅ WIFI CONNECTED"
    );

    Serial.print(
      "ESP32 IP: "
    );

    Serial.println(
      WiFi.localIP()
    );

    Serial.print(
      "BACKEND : "
    );

    Serial.println(
      serverURL
    );

  } else {

    Serial.println(
      "⚠️ Wi-Fi unavailable"
    );

    Serial.println(
      "AGROCORE LOCAL AUTONOMY CONTINUES"
    );
  }
}


// ============================================================
//                    SEND TELEMETRY
// ============================================================

void sendTelemetry() {

  if (
    WiFi.status() != WL_CONNECTED
  ) {

    return;
  }


  HTTPClient http;

  http.begin(serverURL);

  http.addHeader(
    "Content-Type",
    "application/json"
  );

  http.setTimeout(1500);


  String json = "{";

  json +=
    "\"zone1_moisture\":" +
    String(soil1Moisture, 1) + ",";

  json +=
    "\"zone2_moisture\":" +
    String(soil2Moisture, 1) + ",";

  json +=
    "\"rain\":" +
    String(rainPercentage, 1) + ",";

  json +=
    "\"temperature\":" +
    String(temperature, 1) + ",";

  json +=
    "\"humidity\":" +
    String(humidity, 1) + ",";

  // Never send fake 0 when ultrasonic fails
  if (tankSensorValid) {

    json +=
      "\"tank_level\":" +
      String(tankLevel, 1) + ",";

    json +=
      "\"tank_distance\":" +
      String(tankDistance, 2) + ",";

  } else {

    json +=
      "\"tank_level\":-1,";

    json +=
      "\"tank_distance\":-1,";
  }


  json +=
    "\"pump\":" +
    String(
      pumpState ? "true" : "false"
    );

  json += "}";


  int responseCode =
    http.POST(json);


  Serial.print(
    "HTTP CODE      : "
  );

  Serial.println(
    responseCode
  );


  if (responseCode > 0) {

    String response =
      http.getString();

    Serial.print(
      "BACKEND RESPONSE: "
    );

    Serial.println(
      response
    );
  }


  http.end();
}


// ============================================================
//                         SETUP
// ============================================================

void setup() {

  Serial.begin(115200);

  delay(1000);


  // ==========================================================
  // SAFE PUMP STARTUP
  // ==========================================================

  pinMode(
    PUMP_RELAY,
    OUTPUT
  );

  digitalWrite(
    PUMP_RELAY,
    HIGH
  );

  pumpState = false;


  // ==========================================================
  // SENSOR PINS
  // ==========================================================

  pinMode(
    SOIL1_PIN,
    INPUT
  );

  pinMode(
    SOIL2_PIN,
    INPUT
  );

  pinMode(
    RAIN_PIN,
    INPUT
  );

  pinMode(
    TRIG_PIN,
    OUTPUT
  );

  pinMode(
    ECHO_PIN,
    INPUT
  );


  // ==========================================================
  // DHT
  // ==========================================================

  dht.begin();


  // ==========================================================
  // STARTUP
  // ==========================================================

  Serial.println();
  Serial.println();
  Serial.println(
    "============================================================"
  );

  Serial.println(
    "                    🌱 AGROCORE ECU"
  );

  Serial.println(
    "       AUTONOMOUS AGRICULTURAL INTELLIGENCE"
  );

  Serial.println(
    "============================================================"
  );

  Serial.println();

  Serial.println(
    "🚀 SYSTEM INITIALIZING..."
  );


  // ==========================================================
  // WIFI
  // ==========================================================

  connectWiFi();


  delay(1000);


  // ==========================================================
  // FIRST SENSOR READ
  // ==========================================================

  readSensors();

  readDHT();

  runDecisionEngine();

  printDashboard();


  lastSensorRead =
    millis();

  lastDHTRead =
    millis();

  lastTelemetry =
    millis();

  lastWiFiAttempt =
    millis();
}


// ============================================================
//                          LOOP
// ============================================================

void loop() {

  unsigned long now =
    millis();


  // ==========================================================
  // NORMAL SENSOR UPDATE
  // ==========================================================

  if (
    now - lastSensorRead >=
    SENSOR_INTERVAL
  ) {

    lastSensorRead = now;

    readSensors();

    runDecisionEngine();

    printDashboard();
  }


  // ==========================================================
  // DHT11 UPDATE
  // ==========================================================

  if (
    now - lastDHTRead >=
    DHT_INTERVAL
  ) {

    lastDHTRead = now;

    readDHT();
  }


  // ==========================================================
  // WIFI RECOVERY
  // ==========================================================

  if (
    WiFi.status() != WL_CONNECTED &&
    now - lastWiFiAttempt >=
    WIFI_RETRY_INTERVAL
  ) {

    lastWiFiAttempt = now;

    connectWiFi();
  }


  // ==========================================================
  // TELEMETRY
  // ==========================================================

  if (
    now - lastTelemetry >=
    TELEMETRY_INTERVAL
  ) {

    lastTelemetry = now;

    sendTelemetry();
  }


  delay(50);
}