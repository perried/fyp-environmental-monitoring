#pragma once
#include <stdint.h>

namespace NodeAlerts {
void begin();
void temperatures(bool active, bool healthy, int64_t timestamp, bool pending = false, bool recovering = false);
bool temperatureActive();
void humidity(float value, int64_t timestamp);
void configurationChanged();
void gas(bool valid, bool detected, int64_t timestamp);
bool smokeActive();
const char* smokeAlertId();
bool smokeResetApplied(const char* alertId);
const char* resetSmoke(const char* alertId, bool confirmedClear, int64_t timestamp);
void power(bool lost, int64_t timestamp);
// Durable priority queue: application receipt, never MQTT PUBACK, releases storage.
const char* pending();
bool accepted(const char* messageId);
bool queued();
bool routine(const char* id, const char* payload);
void simulate(unsigned kind, int64_t timestamp);
void poll();
}
