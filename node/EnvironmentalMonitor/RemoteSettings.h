#pragma once
#include <stddef.h>

namespace RemoteSettings {
void begin();
void receive(const char* data, size_t length);
void poll();
float temperature();
float humidityLow();
float humidityHigh();
const char* acknowledgment();
void acknowledgmentQueued();
}
