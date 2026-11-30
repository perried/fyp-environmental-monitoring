#include <Arduino.h>
#include <Preferences.h>
#include <cJSON.h>
#include <cmath>
#include <cstring>
#include <time.h>
#include "Config.h"
#include "RemoteActuators.h"
#include "SafetyOutputs.h"

namespace {
const char* names[] = {"fan", "buzzer"};
const char* modes[] = {"AUTO", "ON", "OFF"};
struct Command { uint32_t revision = 0; uint32_t mode = 0; int64_t expires = 0; };
struct Control {
  Command command;
  bool output = false, dirty = false;
  uint32_t deadline = 0, lastReport = 0;
  char ack[512] = {};
  char error[40] = {};
  uint32_t rejectedRevision = 0;
  unsigned effective = 0;
  const char* reason = "";
} controls[2];
Preferences prefs;
bool available = false;
portMUX_TYPE mailboxLock = portMUX_INITIALIZER_UNLOCKED;
char mailbox[2][512] = {};
bool waiting[2] = {};
bool same(const Command& a, const Command& b) {
  return a.revision == b.revision && a.mode == b.mode && a.expires == b.expires;
}
void reject(Control& c, uint32_t revision, const char* reason) {
  c.rejectedRevision = revision;
  snprintf(c.error, sizeof(c.error), "%s", reason);
  c.dirty = true;
}
}

namespace RemoteActuators {
void begin() {
  available = prefs.begin("cems-actuators", false);
  for (unsigned i = 0; i < 2; ++i) {
    Command saved;
    if (available && prefs.getBytesLength(names[i]) == sizeof(saved) &&
        prefs.getBytes(names[i], &saved, sizeof(saved)) == sizeof(saved) &&
        saved.revision <= 2147483647 && saved.mode <= 2 && saved.expires >= 0) {
      controls[i].command = saved;
      controls[i].deadline = millis() + 300000;
      controls[i].dirty = true;
    }
  }
}
void receive(unsigned index, const char* data, size_t length) {
  if (index >= 2 || !length || length >= sizeof(mailbox[0])) return;
  portENTER_CRITICAL(&mailboxLock);
  memcpy(mailbox[index], data, length); mailbox[index][length] = '\0'; waiting[index] = true;
  portEXIT_CRITICAL(&mailboxLock);
}
void poll() {
  for (unsigned i = 0; i < 2; ++i) {
    char input[512];
    portENTER_CRITICAL(&mailboxLock);
    const bool ready = waiting[i];
    if (ready) { memcpy(input, mailbox[i], sizeof(input)); waiting[i] = false; }
    portEXIT_CRITICAL(&mailboxLock);
    if (!ready) continue;
    cJSON* root = cJSON_Parse(input);
    const auto* node = cJSON_GetObjectItemCaseSensitive(root, "node_id");
    const auto* actuator = cJSON_GetObjectItemCaseSensitive(root, "actuator");
    const auto* version = cJSON_GetObjectItemCaseSensitive(root, "schema_version");
    const auto* revision = cJSON_GetObjectItemCaseSensitive(root, "revision");
    const auto* mode = cJSON_GetObjectItemCaseSensitive(root, "mode");
    const auto* expires = cJSON_GetObjectItemCaseSensitive(root, "expires_at");
    if (!cJSON_IsString(node) || strcmp(node->valuestring, Config::nodeId) ||
        !cJSON_IsString(actuator) || strcmp(actuator->valuestring, names[i]) ||
        !cJSON_IsNumber(version) || version->valuedouble != 1 ||
        !cJSON_IsNumber(revision) || !std::isfinite(revision->valuedouble) ||
        revision->valuedouble < 1 || revision->valuedouble > 2147483647 || floor(revision->valuedouble) != revision->valuedouble) {
      cJSON_Delete(root); continue;
    }
    Control& c = controls[i];
    const uint32_t rev = static_cast<uint32_t>(revision->valuedouble);
    int selected = -1;
    if (cJSON_IsString(mode)) for (int m = 0; m < 3; ++m) if (!strcmp(mode->valuestring, modes[m])) selected = m;
    const int64_t utc = time(nullptr);
    if (selected < 0 || !cJSON_IsNumber(expires) || !std::isfinite(expires->valuedouble) ||
        floor(expires->valuedouble) != expires->valuedouble || expires->valuedouble < 0 || expires->valuedouble > 4102444800.0 ||
        (selected == 0 && expires->valuedouble != 0) || (selected != 0 && (expires->valuedouble == 0 || expires->valuedouble > utc + 302))) {
      reject(c, rev, "invalid_command");
    } else {
      Command next{rev, static_cast<uint32_t>(selected), static_cast<int64_t>(expires->valuedouble)};
      if (rev < c.command.revision) reject(c, rev, "stale_revision");
      else if (rev == c.command.revision && !same(next, c.command)) reject(c, rev, "revision_conflict");
      else if (rev > c.command.revision && (!available || prefs.putBytes(names[i], &next, sizeof(next)) != sizeof(next))) reject(c, rev, "storage_failed");
      else {
        if (rev > c.command.revision) c.deadline = millis() + 300000;
        c.command = next; c.error[0] = '\0'; c.dirty = true;
      }
    }
    cJSON_Delete(root);
  }
}
void update(bool automaticFan, bool smokeAlarm, bool temperatureFault, int64_t utcSeconds) {
  for (unsigned i = 0; i < 2; ++i) {
    Control& c = controls[i];
    unsigned effective = c.command.mode;
    const char* reason = "";
    if (effective && utcSeconds <= 0) { effective = 0; reason = "clock_unavailable"; }
    else if (effective && (utcSeconds >= c.command.expires || static_cast<int32_t>(millis() - c.deadline) >= 0)) { effective = 0; reason = "expired"; }
    bool on = effective == 0 ? (i == 0 ? automaticFan : smokeAlarm) : effective == 1;
    on = safetyOutput(i, on, automaticFan, smokeAlarm, effective != 0);
    if (effective == 0 && i == 0 && automaticFan) { on = true; reason = "temperature_safety"; }
    if (effective == 0 && i == 0 && Config::fanOnSensorFault && temperatureFault) { on = true; reason = "sensor_fault"; }
    if (effective == 0 && i == 1 && smokeAlarm) { on = true; reason = "smoke_alarm"; }
    if (effective && ((i == 0 && automaticFan) || (i == 1 && smokeAlarm))) reason = i == 1 && effective == 2 && smokeAlarm ? "smoke_silenced" : "manual_override";
    if (on != c.output || effective != c.effective || strcmp(reason, c.reason)) c.dirty = true;
    c.output = on; c.effective = effective; c.reason = reason;
    const uint8_t pin = i == 0 ? Config::fanPin : Config::buzzerPin;
    const uint8_t level = i == 0 ? Config::fanActiveLevel : Config::buzzerActiveLevel;
    digitalWrite(pin, on ? level : !level);
    if ((c.command.revision || c.error[0]) && (c.dirty || millis() - c.lastReport >= 10000)) {
      const time_t epoch = static_cast<time_t>(utcSeconds);
      struct tm utc;
      gmtime_r(&epoch, &utc);
      char eventTime[32];
      strftime(eventTime, sizeof(eventTime), "%Y-%m-%dT%H:%M:%SZ", &utc);
      snprintf(c.ack, sizeof(c.ack),
          "{\"schema_version\":1,\"node_id\":\"%s\",\"actuator\":\"%s\",\"revision\":%lu,\"mode\":\"%s\",\"expires_at\":%lld,\"status\":\"%s\",\"output_on\":%s,\"effective_mode\":\"%s\",\"override_reason\":\"%s\",\"error\":\"%s\",\"event_time\":\"%s\"}",
          Config::nodeId, names[i], static_cast<unsigned long>(c.error[0] ? c.rejectedRevision : c.command.revision), modes[c.command.mode],
          static_cast<long long>(c.command.expires), c.error[0] ? "rejected" : "applied", on ? "true" : "false", modes[effective], reason, c.error, eventTime);
      c.lastReport = millis(); c.dirty = false;
    }
  }
}
bool resetBuzzerToAutomatic() {
  Control& c = controls[1];
  Command next = c.command; next.mode = 0; next.expires = 0;
  if (!available || prefs.putBytes(names[1], &next, sizeof(next)) != sizeof(next)) return false;
  c.command = next; c.error[0] = 0; c.dirty = true;
  return true;
}
bool fanOn() { return controls[0].output; }
bool buzzerOn() { return controls[1].output; }
const char* acknowledgment(unsigned i) { return i < 2 && controls[i].ack[0] ? controls[i].ack : nullptr; }
void acknowledgmentQueued(unsigned i) { if (i < 2) controls[i].ack[0] = '\0'; }
}
