#pragma once
#include <cmath>
#include "TemperatureAlarm.h"

struct MonitorState {
  TemperatureAlarm temperatureAlarm;
  float temperature1 = NAN;
  float humidity1 = NAN;
  static float validHumidity(float value) {
    return std::isfinite(value) && value >= 0.0f && value <= 100.0f ? value : NAN;
  }
  bool powerKnown = false;
  bool powerLoss = false;
  bool sensorFault() const {
    return temperatureAlarm.fault;
  }
  bool overheated(float limit) const {
    return temperatureAlarm.active;
  }
  bool fan(float limit, bool onFault) const {
    return overheated(limit) || (onFault && sensorFault());
  }
  const char* status(float limit) const {
    if (powerKnown && powerLoss) return "BLACKOUT";
    if (sensorFault()) return "TEMP SENSOR ERROR";
    if (overheated(limit)) return "OVERHEATING";
    return "NORMAL";
  }
};
