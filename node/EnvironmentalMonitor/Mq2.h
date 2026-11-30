#pragma once

// One MQ-2 analog sensor via MCP3008; calibration lives in Mq2.cpp.
namespace Mq2 {
void begin();
void poll();
void report();
// Warming, invalid or fault-recovering sensors must not be published as clear.
bool reading(bool& detected);
// Local alarm follows the latched detection, including through sensor faults.
bool smokeAlarm();
// Fresh, electrically valid readings above the existing clear threshold for its validation period.
bool confirmedClear();
// Returns nullptr when no gas/fault condition needs reporting.
const char* status();
}
