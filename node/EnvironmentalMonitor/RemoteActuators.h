#pragma once
#include <stddef.h>
#include <stdint.h>

namespace RemoteActuators {
void begin();
void receive(unsigned index, const char* data, size_t length);
void poll();
void update(bool automaticFan, bool smokeAlarm, bool temperatureFault, int64_t utcSeconds);
bool resetBuzzerToAutomatic();
bool fanOn();
bool buzzerOn();
const char* acknowledgment(unsigned index);
void acknowledgmentQueued(unsigned index);
}
