#include <Arduino.h>
#include <driver/gpio.h>
#include <DHT.h>
// #include <Wire.h> // LCD temporarily disabled; use Serial Monitor.
#include "Config.h"
// #include "Lcd.h"
#include "Monitor.h"
#include "Mq2.h"
#include "NodeNetwork.h"
#include "Telemetry.h"
#include "NodeAlerts.h"
#include "RemoteSettings.h"
#include "RemoteActuators.h"
#include "PowerInput.h"

namespace {
// Explicit declarations keep Arduino's generated prototypes out of helpers.
void setRelay(uint8_t pin, uint8_t activeLevel, bool on);
void updateOutputs();
void formatTemperature(float value, char* target, size_t size);
void report();

DHT dht1(Config::dht1Pin, Config::dhtType);
// HardwareSerial nocSerial(2); // Virtual terminal temporarily disabled.
// Lcd lcd;
MonitorState state;
PowerInput powerInput;
uint32_t lastPower = 0;
uint32_t lastTemperature = 0;
uint32_t lastGas = 0;
uint32_t lastReport = 0;

void setRelay(uint8_t pin, uint8_t activeLevel, bool on) {
  digitalWrite(pin, on ? activeLevel : !activeLevel);
}

void updateOutputs() {
  RemoteActuators::update(state.fan(RemoteSettings::temperature(), Config::fanOnSensorFault),
                          (Mq2::smokeAlarm() || NodeAlerts::smokeActive()), state.sensorFault(), Telemetry::utcSeconds());
}

void formatTemperature(float value, char* target, size_t size) {
  if (std::isfinite(value)) snprintf(target, size, "%.1f", value);
  else snprintf(target, size, "ERR");
}

void report() {
  char temperature[12], humidity[12];
  formatTemperature(state.temperature1, temperature, sizeof(temperature));
  formatTemperature(state.humidity1, humidity, sizeof(humidity));
  char block[384];
  snprintf(block, sizeof(block),
           "----------------------------------\r\n"
           "Node: %s  Uptime: %lu ms\r\n"
           "Temperature: %s C  Cooling: %s\r\n"
           "Humidity: %s %%RH\r\nPower: %s\r\n"
           "Buzzer: %s\r\nTemp fault: %d\r\nStatus: %s\r\n",
           Config::nodeId, static_cast<unsigned long>(millis()), temperature,
           RemoteActuators::fanOn() ? "ON" : "OFF",
           humidity, !state.powerKnown ? "CHECKING" : state.powerLoss ? "LOST" : "PRESENT",
           RemoteActuators::buzzerOn() ? "ON" : "OFF", state.sensorFault(),
           Mq2::status() ? Mq2::status() : state.status(RemoteSettings::temperature()));
  Serial.print(block);
  Serial.printf("Smoke latch: %s (manual clear required for latched alarm).\n", NodeAlerts::smokeActive()?"LATCHED":"clear");
  Mq2::report();
  // nocSerial.print(block); // Virtual terminal remains disabled.
}
}

void setup() {
  // Arduino ESP32 3.x rejects digitalWrite before pinMode. Preload the
  // hardware output latches directly before enabling either output.
  gpio_set_level(static_cast<gpio_num_t>(Config::fanPin), !Config::fanActiveLevel);
  gpio_set_level(static_cast<gpio_num_t>(Config::buzzerPin), !Config::buzzerActiveLevel);
  pinMode(Config::fanPin, OUTPUT);
  pinMode(Config::buzzerPin, OUTPUT);
  setRelay(Config::fanPin, Config::fanActiveLevel, false);
  setRelay(Config::buzzerPin, Config::buzzerActiveLevel, false);
  pinMode(Config::powerPin, INPUT_PULLUP);
  Serial.begin(115200);
  Serial.println("Environmental monitor starting; waiting for sensor readings...");
  // nocSerial.begin(Config::nocBaud, SERIAL_8N1, Config::nocRxPin, Config::nocTxPin);
  dht1.begin();
  Mq2::begin();
  updateOutputs();
  NodeNetwork::begin();
  Telemetry::begin();
  state.temperatureAlarm.active = NodeAlerts::temperatureActive();
  /* LCD initialization temporarily disabled.
  Wire.begin(Config::sdaPin, Config::sclPin, 100000);
  Wire.setTimeOut(25);
  lcd.begin();
  // if (!lcd.available()) Serial.println("LCD unavailable; check address and wiring.");
  lcd.line(0, "ENVIR. MON. SYSTEM");
  lcd.line(1, "ESP32-WROOM-32D");
  lcd.line(2, "Starting sensors...");
  lcd.line(3, Config::fanOnSensorFault ? "Cooling fail-safe ON" : "Waiting for readings");
  */
  // Give DHTs their initial stabilization interval without stopping the loop.
  lastTemperature = lastReport = millis();
}

void loop() {
  NodeNetwork::poll();
  const uint32_t now = millis();
  if (now - lastPower >= Config::digitalIntervalMs) {
    lastPower = now;
    if (powerInput.sample(digitalRead(Config::powerPin) == Config::powerLostLevel,
                          now, Config::powerConfirmMs)) {
      state.powerKnown = true;
      state.powerLoss = powerInput.lost;
      Serial.printf("Power: %s (PC817 GPIO27 confirmed).\n",
                    state.powerLoss ? "LOST" : "PRESENT / RESTORED");
    }
    if (state.powerKnown) Telemetry::power(state.powerLoss);
  }
  if (now - lastGas >= Config::gasIntervalMs) {
    lastGas = now;
    Mq2::poll();
    updateOutputs();
    bool detected = false;
    const bool valid = Mq2::reading(detected);
    Telemetry::gas(valid, detected);
  }
  if (now - lastTemperature >= Config::temperatureIntervalMs) {
    lastTemperature = now;
    // The library bounds pulse waits and returns NAN on timeout/checksum errors.
    state.temperature1 = dht1.readTemperature();
    // Humidity uses the same cached DHT frame; do not force another bus read.
    state.humidity1 = MonitorState::validHumidity(dht1.readHumidity());
    state.temperatureAlarm.sample(state.temperature1, now, RemoteSettings::temperature(),
        Config::temperatureHysteresisC, Config::temperatureAlertConfirmMs, Config::temperatureAlertClearMs);
    state.temperature1 = state.temperatureAlarm.raw;
    Telemetry::temperatures(state.temperatureAlarm);
    Telemetry::humidities(state.humidity1);
    updateOutputs();
  }
  if (now - lastReport >= Config::reportIntervalMs) {
    lastReport = now;
    report();
  }
  Telemetry::poll();
  updateOutputs();
  delay(1); // Yield to ESP32 background tasks.
}
