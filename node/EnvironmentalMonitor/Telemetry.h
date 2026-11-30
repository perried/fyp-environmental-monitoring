#pragma once
#include <stdint.h>
#include "TemperatureAlarm.h"

namespace Telemetry {
void begin();
void poll();
int64_t utcSeconds();
void temperatures(const TemperatureAlarm& alarm);
void humidities(float value);
void power(bool lost);
void gas(bool valid, bool detected);
}
