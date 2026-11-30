#pragma once
#include <stddef.h>
namespace SmokeReset {
void begin();
void receive(const char* data, size_t length);
void poll();
const char* acknowledgment();
void acknowledgmentQueued();
}
