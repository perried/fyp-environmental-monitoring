#pragma once
#include <Arduino.h>
#include <DHT.h>

#ifndef CEMS_OBJECTIVE2_SIMULATION
#define CEMS_OBJECTIVE2_SIMULATION 0
#endif

namespace Config {
// GPIO numbers, not physical module pin numbers. Rewire the Proteus circuit.
constexpr uint8_t dht1Pin = 26;
constexpr uint8_t dhtType = DHT22;
constexpr uint8_t powerPin = 27; // PC817 collector; 10 kOhm pull-up to 3V3.
constexpr uint8_t sdaPin = 21;
constexpr uint8_t sclPin = 22;
constexpr uint8_t fanPin = 32;
// TMB12A05 active 5 V buzzer via an active-HIGH transistor driver.
constexpr uint8_t buzzerPin = 33;
constexpr uint8_t mcpCsPin = 5;
constexpr uint8_t spiSckPin = 18;
constexpr uint8_t spiMisoPin = 19;
constexpr uint8_t spiMosiPin = 23;
constexpr uint32_t gasIntervalMs = 500;
// Restart the heater stabilization guard on every ESP32 boot (power unverified).
// Supervisor-requested 60-second presentation trial (previously 300000 ms).
constexpr uint32_t MQ2_WARMUP_MS = 60000;
static_assert(fanPin != mcpCsPin && fanPin != spiSckPin &&
              fanPin != spiMisoPin && fanPin != spiMosiPin,
              "Fan must not share an MCP3008 SPI pin");
static_assert(buzzerPin != fanPin && buzzerPin != dht1Pin &&
              buzzerPin != mcpCsPin && buzzerPin != spiSckPin &&
              buzzerPin != spiMisoPin && buzzerPin != spiMosiPin &&
              buzzerPin != sdaPin && buzzerPin != sclPin,
              "Buzzer must use a separate GPIO");
// Virtual terminal / NOC UART temporarily disabled.
// constexpr int8_t nocRxPin = 16;
// constexpr int8_t nocTxPin = 17;
// constexpr uint32_t nocBaud = 9600;
constexpr uint8_t lcdAddress = 0x3F;
// Preserve simulation polarity; check actual modules before connecting loads.
constexpr uint8_t fanActiveLevel = HIGH;
constexpr uint8_t buzzerActiveLevel = HIGH;
constexpr uint8_t powerLostLevel = HIGH;
constexpr uint32_t powerConfirmMs = 250;
constexpr float temperatureLimitC = 27.0f;
// Objective 4: shared local alarm and cooling decision.
constexpr uint32_t temperatureAlertConfirmMs = 10000;
constexpr float temperatureHysteresisC = 1.0f;
constexpr uint32_t temperatureAlertClearMs = 10000;
constexpr uint32_t temperatureIntervalMs = 2000;
constexpr uint32_t digitalIntervalMs = 50;
constexpr uint32_t reportIntervalMs = 2500;
constexpr uint32_t wifiConnectTimeoutMs = 10000;
constexpr uint32_t wifiRetryIntervalMs = 5000;
// Connectivity troubleshooting: more tolerant TLS timing, no modem sleep.
constexpr bool wifiSleepEnabled = false;
constexpr int mqttNetworkTimeoutMs = 20000;
// Temporary laptop-hotspot mode. Set both true to restore TLS/account login.
constexpr bool mqttUseTls = false;
constexpr bool mqttUseAuthentication = false;
// Select 1 or 2 when compiling for the two independent equipment rooms.
#ifndef CEMS_NODE_NUMBER
#define CEMS_NODE_NUMBER 1
#endif
#if CEMS_NODE_NUMBER == 1
constexpr char nodeId[] = "NODE001";
constexpr char temperature1Id[] = "N1_TEMP01";
constexpr char humidity1Id[] = "N1_HUM01";
constexpr char gas1Id[] = "N1_SMK01";
constexpr char powerId[] = "N1_PWR01";
#elif CEMS_NODE_NUMBER == 2
constexpr char nodeId[] = "NODE002";
constexpr char temperature1Id[] = "N2_TEMP01";
constexpr char humidity1Id[] = "N2_HUM01";
constexpr char gas1Id[] = "N2_SMK01";
constexpr char powerId[] = "N2_PWR01";
#else
#error "CEMS_NODE_NUMBER must be 1 or 2"
#endif
constexpr uint32_t publishIntervalMs = 5000;
constexpr char ntpServer1[] = "pool.ntp.org";
constexpr char ntpServer2[] = "time.google.com";
// Keep cooling on if the room's temperature sensor fails.
constexpr bool fanOnSensorFault = true;
}
