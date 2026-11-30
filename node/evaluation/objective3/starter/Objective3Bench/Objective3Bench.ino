// Objective 3 EXPERIMENTAL BENCH SKETCH — DO NOT REPLACE NODE001 PRODUCTION FIRMWARE.
// Use a spare ESP32, or manually merge the tested logic into the current application.
// Requires Arduino libraries: DHT sensor library (Adafruit), PubSubClient.
// GPIO26 matches existing DHT22 wiring; change only if spare bench differs.
#include <Arduino.h>
#include <WiFi.h>
#include <PubSubClient.h>
#include <DHT.h>
#include "Objective3Aggregator.h"

// Fill these for your isolated lab network.
static const char* WIFI_SSID = "REPLACE_WITH_SSID";
static const char* WIFI_PASSWORD = "REPLACE_WITH_WIFI_PASSWORD";
static const char* MQTT_HOST = "REPLACE_WITH_NOC_BROKER_IP";
static const uint16_t MQTT_PORT = 1883;
static const char* MQTT_USER = "";  // leave blank if anonymous lab broker
static const char* MQTT_PASSWORD = "";

static const char* NODE_ID = "NODE001_P3_BENCH";
static const char* MQTT_BASE = "fyp/objective3/NODE001_P3_BENCH/";
static const int DHT_PIN = 26;
// true = exact synthetic +2 C/hour sensor values, no physical heating required.
// false = genuine DHT22 readings; environmental trend must be measured independently.
static const bool SYNTHETIC_INPUT = true;
static const bool SYNTHETIC_RAMP = true;  // false = flat negative control

static const uint32_t SAMPLE_INTERVAL_MS = 5000UL;
static const uint32_t TEST_DURATION_MS = 3600000UL;
DHT dht(DHT_PIN, DHT22);
WiFiClient wifiClient;
PubSubClient mqtt(wifiClient);
cems_p3::Aggregator aggregator;
uint32_t startMs = 0, nextSampleMs = 0;
uint32_t successful[3] = {0,0,0}, failed[3] = {0,0,0};
uint32_t payloadBytes[3] = {0,0,0}, mqttFrameBytes[3] = {0,0,0};
bool started = false, finished = false, invalidTiming = false;

void handleEmission(const cems_p3::Emission& record, void*) {
  const int mode = int(record.mode);
  char payload[300];
  size_t length = cems_p3::encodeJson(record, NODE_ID, payload, sizeof(payload));
  char topic[100];
  snprintf(topic, sizeof(topic), "%s%s", MQTT_BASE, cems_p3::modeName(record.mode));
  if (length == 0 || !mqtt.connected()) {
    ++failed[mode];
    Serial.printf("P3,DROPPED,%s,time=%lu\n", cems_p3::modeName(record.mode),
                  (unsigned long)record.endMs);
    return;
  }
  bool ok = mqtt.publish(topic, (const uint8_t*)payload, (unsigned int)length, false);
  if (ok) {
    ++successful[mode];
    payloadBytes[mode] += (uint32_t)length;
    mqttFrameBytes[mode] += (uint32_t)cems_p3::mqttQoS0Bytes(strlen(topic), length);
  } else ++failed[mode];
  Serial.printf("P3,TX,%s,%u,%u,%d\n", cems_p3::modeName(record.mode),
    (unsigned)length,
    (unsigned)cems_p3::mqttQoS0Bytes(strlen(topic), length), (int)ok);
}

void setup() {
  Serial.begin(115200);
  dht.begin();
  WiFi.mode(WIFI_STA);
  WiFi.begin(WIFI_SSID, WIFI_PASSWORD);
  mqtt.setServer(MQTT_HOST, MQTT_PORT);
  mqtt.setBufferSize(512);
  Serial.println("P3,BENCH,NOT_PRODUCTION");
  Serial.printf("P3,INPUT,%s,%s\n", SYNTHETIC_INPUT ? "SYNTHETIC" : "DHT22",
                SYNTHETIC_RAMP ? "RAMP" : "FLAT");
}

void loop() {
  if (finished) { delay(100); return; }
  if (WiFi.status() != WL_CONNECTED) { delay(500); return; }
  if (!mqtt.connected()) {
    static uint32_t lastTry = 0;
    if ((uint32_t)(millis()-lastTry) >= 3000UL || lastTry == 0) {
      lastTry = millis();
      bool ok = MQTT_USER[0] ? mqtt.connect(NODE_ID,MQTT_USER,MQTT_PASSWORD)
                             : mqtt.connect(NODE_ID);
      Serial.printf("P3,MQTT,%s\n",ok ? "CONNECTED" : "RETRY");
    }
    // If connection drops during the experiment, abandon as an invalid bandwidth run.
    if (started) invalidTiming = true;
    return;
  }
  mqtt.loop();
  if (!started) {
    started = true; startMs = millis(); nextSampleMs = startMs;
    Serial.println("P3,START,3600s");
  }
  uint32_t now = millis();
  if ((int32_t)(now-nextSampleMs) < 0) return;
  uint32_t elapsed = uint32_t(nextSampleMs-startMs);
  if (uint32_t(now-nextSampleMs)>1000UL) invalidTiming = true;
  if (elapsed >= TEST_DURATION_MS) {
    aggregator.advance(TEST_DURATION_MS, handleEmission, NULL);
    finished = true;
    Serial.println("P3,END,mode,messages,payload_bytes,mqtt_bytes,failed");
    for(int i=0;i<3;i++) {
      Serial.printf("P3,SUMMARY,%s,%lu,%lu,%lu,%lu\n",
        cems_p3::modeName((cems_p3::Mode)i),
        (unsigned long)successful[i], (unsigned long)payloadBytes[i],
        (unsigned long)mqttFrameBytes[i], (unsigned long)failed[i]);
    }
    Serial.printf("P3,VALID_TIMING,%s\n", invalidTiming ? "NO" : "YES");
    return;
  }
  nextSampleMs += SAMPLE_INTERVAL_MS;
  float t, h;
  if (SYNTHETIC_INPUT) {
    t = 25.0f + (SYNTHETIC_RAMP ? 2.0f * (float(elapsed)/3600000.0f) : 0.0f);
    h = 52.0f;
  } else {
    t = dht.readTemperature();
    h = dht.readHumidity();
    if (!isfinite(t) || !isfinite(h)) Serial.println("P3,DHT,INVALID_READ");
  }
  aggregator.onSample(elapsed,t,h,handleEmission,NULL);
}
