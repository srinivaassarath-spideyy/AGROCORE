#include <cstring>


#include <DHT.h>
#include "irrigation_policy.h"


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
bool policySensorsValid = false;
uint32_t policySampleTime = 0;
agrocore::IrrigationPolicy irrigationPolicy;
bool requestedPump = false;
const char* lastPolicyReason = nullptr;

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




// ============================================================
//                      PUMP OFF
// ============================================================

void pumpOFF() {
  // Shadow sketch never requests a physical relay activation.
  digitalWrite(PUMP_RELAY, HIGH);
  pumpState = false;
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
    tankDistance = -1;
    tankLevel = -1;
  }

  // Provisional ADC rail guard for soil channels. Rain at 4095 can be dry.
  // This does not detect every disconnected, drifting or stuck sensor.
  policySensorsValid = soil1Raw > 0 && soil1Raw < 4095 &&
                       soil2Raw > 0 && soil2Raw < 4095 &&
                       rainRaw >= 0 && rainRaw <= 4095 && tankSensorValid;
  policySampleTime = static_cast<uint32_t>(millis());
}


// ============================================================
//                    DECISION ENGINE
// ============================================================

void runDecisionEngine() {
  const agrocore::Sample sample = {
    soil1Moisture, soil2Moisture, rainPercentage, tankLevel,
    policySensorsValid, policySampleTime
  };
  const auto decision = irrigationPolicy.update(sample, static_cast<uint32_t>(millis()));
  requestedPump = decision.requestPump;
  const char* reason = agrocore::reasonName(decision.reason);
  // Actual pump remains OFF even when the policy requests irrigation.
  pumpOFF();
  decisionText = reason;
  actionText = requestedPump ? "SHADOW REQUEST ON - RELAY OFF" : "SHADOW REQUEST OFF - RELAY OFF";
  if (lastPolicyReason == nullptr || std::strcmp(lastPolicyReason, reason) != 0) {
    Serial.print("POLICY: "); Serial.print(reason);
    Serial.print(" | REQUEST: "); Serial.print(requestedPump ? "ON" : "OFF");
    Serial.println(" | RELAY: OFF (SHADOW)");
    lastPolicyReason = reason;
  }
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




// ============================================================
//                    SEND TELEMETRY
// ============================================================




// ============================================================
//                         SETUP
// ============================================================

void setup() {
  // Physical relay/pump must be disconnected before bench testing.
  digitalWrite(PUMP_RELAY, HIGH);
  pinMode(PUMP_RELAY, OUTPUT);
  pumpOFF();
  Serial.begin(115200);
  pinMode(SOIL1_PIN, INPUT);
  pinMode(SOIL2_PIN, INPUT);
  pinMode(RAIN_PIN, INPUT);
  pinMode(TRIG_PIN, OUTPUT);
  pinMode(ECHO_PIN, INPUT);
  digitalWrite(TRIG_PIN, LOW);
  dht.begin();
  Serial.println("AGROCORE V2 OFFLINE SHADOW MODE - NO PUMP ACTUATION");
  readSensors();
  lastSensorRead = millis();
  runDecisionEngine();
  lastDHTRead = millis();
}


// ============================================================
//                          LOOP
// ============================================================

void loop() {
  runDecisionEngine();
  const unsigned long now = millis();
  if (now - lastSensorRead >= SENSOR_INTERVAL) {
    lastSensorRead = now;
    readSensors();
    runDecisionEngine();
    printDashboard();
  }
  if (now - lastDHTRead >= DHT_INTERVAL) {
    lastDHTRead = now;
    readDHT();
  }
  delay(50);
}