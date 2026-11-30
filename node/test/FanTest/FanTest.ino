#include <Arduino.h>

// Standalone ESP32 fan relay test; matches EnvironmentalMonitor/Config.h.
// Connect GPIO32 to a 3.3 V compatible relay/driver input, not the fan directly.
// Set FAN_ACTIVE_LEVEL to LOW if your relay module is active LOW.
// No external libraries or temperature sensors are required.
// Arduino IDE: ESP32 Dev Module -> Verify -> Upload using your board's port.
// CLI from project root: arduino-cli compile --fqbn esp32:esp32:esp32 node/test/FanTest
// Open Serial Monitor at 115200 baud. Starts OFF, then toggles every 10 seconds.
constexpr uint8_t FAN_PIN = 32;
constexpr uint8_t FAN_ACTIVE_LEVEL = HIGH;
constexpr uint32_t TEST_INTERVAL_MS = 10000;

bool fanOn = false;
uint32_t lastChangeMs = 0;

void setFan(bool on) {
  fanOn = on;
  digitalWrite(FAN_PIN, on ? FAN_ACTIVE_LEVEL
                          : (FAN_ACTIVE_LEVEL == HIGH ? LOW : HIGH));
  // This reports the commanded relay state; there is no fan feedback sensor.
  Serial.println(on ? "Fan command: ON" : "Fan command: OFF");
}

void setup() {
  // Preload the inactive level before enabling the output.
  digitalWrite(FAN_PIN, FAN_ACTIVE_LEVEL == HIGH ? LOW : HIGH);
  pinMode(FAN_PIN, OUTPUT);

  Serial.begin(115200);
  Serial.println("Fan test: GPIO32, 10 seconds OFF / 10 seconds ON");
  setFan(false);
  lastChangeMs = millis();
}

void loop() {
  const uint32_t now = millis();
  if (static_cast<uint32_t>(now - lastChangeMs) >= TEST_INTERVAL_MS) {
    lastChangeMs = now;
    setFan(!fanOn);
  }
}
