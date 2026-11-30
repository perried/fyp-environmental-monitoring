#include "../EnvironmentalMonitor/TemperatureAlarm.h"
#include "../EnvironmentalMonitor/SafetyOutputs.h"
TemperatureAlarm alarm;
extern "C" {
void reset() { alarm = TemperatureAlarm(); }
void sample(float value, unsigned now, float limit, float margin, unsigned confirm, unsigned clear) {
  alarm.sample(value, now, limit, margin, confirm, clear);
}
float raw() { return alarm.raw; }
float median() { return alarm.filtered; }
int active() { return alarm.active; }
int fault() { return alarm.fault; }
int pending() { return alarm.pending; }
int recovery_warning() { return alarm.warningRecovery(); }
int severity() { const char c = alarm.severity()[0]; return c == 'C' ? 2 : c == 'W' ? 1 : 0; }
int status() { const char c = alarm.status()[0]; return c == 'R' ? 3 : c == 'A' ? 2 : c == 'P' ? 1 : c == 'S' ? 4 : c == 'W' ? 5 : 0; }
int count() { return alarm.count; }
int fan() { return alarm.fan(true); }
int output(unsigned index, int requested, int smoke) {
  return safetyOutput(index, requested, alarm.fan(true), smoke);
}
}
