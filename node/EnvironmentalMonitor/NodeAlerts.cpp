#include <Arduino.h>
#include <Preferences.h>
#include <LittleFS.h>
#include "AlertJournal.h"
#include <esp_system.h>
#include <cmath>
#include <cstring>
#include <atomic>
#include <time.h>
#include "Config.h"
#include "NodeAlerts.h"
#include "RemoteSettings.h"

namespace {
constexpr unsigned capacity = 32;
constexpr unsigned legacyCapacity = 8;
using Event = AlertJournal::Event;
struct Active { unsigned level; char id[65]; int64_t onset; };
struct Journal {
  uint32_t version;
  unsigned count;
  Active active[4];
  Event queue[capacity];
};
struct LegacyEvent { char id[81]; char payload[640]; };
struct LegacyJournal {
  uint32_t version;
  unsigned count;
  Active active[2];
  LegacyEvent queue[legacyCapacity];
};
struct LegacyJournalV2 {
  uint32_t version;
  unsigned count;
  Active active[3];
  LegacyEvent queue[legacyCapacity];
};
struct LegacyJournalV3 { uint32_t version; unsigned count; Active active[4]; LegacyEvent queue[legacyCapacity]; };
Journal journal = {};
Journal next = {}; // Scratch storage stays off the small Arduino loop-task stack.
Preferences prefs;
Preferences smokePrefs;
struct SmokeSafety { uint32_t magic = 0x534d4b31; bool latched = false; char resetId[65] = {}; };
SmokeSafety smokeSafety;
bool smokeStorage = false;
bool smokePersisted = false;
bool saveSmoke(const SmokeSafety& value) {
  if (!smokeStorage || smokePrefs.putBytes("state", &value, sizeof(value)) != sizeof(value)) return false;
  smokePersisted = value.latched;
  return true;
}
bool available = false;
std::atomic<bool> receipt{false};
// Receipt callback only compares this immutable head ID, protected across tasks.
portMUX_TYPE receiptLock = portMUX_INITIALIZER_UNLOCKED;
char waitingId[81] = {};
bool humidityTiming = false;
unsigned humidityCandidate = 0;
uint32_t humiditySince = 0;
uint32_t lastStorageError = 0;

AlertJournal::Disk disk;
unsigned waitingIndex = 0;
uint32_t generated = 0, stored = 0, acknowledgedEvents = 0, rejected = 0;
uint32_t lastMetrics = 0;
unsigned observedLevels[4] = {};

bool save(const Journal& candidate) {
  // Only occupied entries are written. No writes for retries or unchanged conditions.
  const size_t length = offsetof(Journal, queue) + candidate.count * sizeof(Event);
  if (!available || !disk.commit(&candidate, length)) {
    if (!lastStorageError || millis() - lastStorageError > 10000) {
      Serial.println("Alerts: LittleFS commit failed; prior committed bank retained; transition will retry.");
      lastStorageError = millis();
    }
    return false;
  }
  journal = candidate;
  return true;
}

void formatTime(int64_t timestamp, char* target, size_t size) {
  time_t seconds = timestamp / 1000000;
  tm utc;
  gmtime_r(&seconds, &utc);
  char date[24];
  strftime(date, sizeof(date), "%Y-%m-%dT%H:%M:%S", &utc);
  snprintf(target, size, "%s.%06ldZ", date, static_cast<long>(timestamp % 1000000));
}

bool append(Journal& next, unsigned index, bool opening, unsigned level,
            const char* alertId, int64_t timestamp) {
  if (next.count >= capacity) return false;
  Event& event = next.queue[next.count];
  snprintf(event.id, sizeof(event.id), "%s-%s", alertId, opening ? "open" : "close");
  char at[36];
  formatTime(timestamp, at, sizeof(at));
  int length;
  const int priority = index == 1 || index == 2 ? 1 : 2;
  event.priority = priority;
  if (opening) {
    const char* severity = index == 3 || level == 1 || level == 3 ? "WARNING" : "CRITICAL";
    char message[180];
    if (index == 0) {
      snprintf(message, sizeof(message), level == 3 ? "Temperature cooling; Warning until at or below %.1f C for %lu seconds; cooling remains on." :
          level == 1 ? "Room temperature above %.1f C; validation pending (confirmation %lu seconds)." :
          "Room temperature above %.1f C for %lu seconds (median-5 and temporal validation).",
          level == 3 ? RemoteSettings::temperature() - Config::temperatureHysteresisC : RemoteSettings::temperature(),
          static_cast<unsigned long>((level == 3 ? Config::temperatureAlertClearMs : Config::temperatureAlertConfirmMs) / 1000));
    } else if (index == 1) {
      snprintf(message, sizeof(message), "Room MQ-2 confirms sustained gas/smoke detection (single-sensor temporal validation).");
    } else if (index == 2) {
      snprintf(message, sizeof(message), "Mains power lost (PC817 input confirmed).");
    } else {
      snprintf(message, sizeof(message), "Room humidity outside %.1f-%.1f %%RH for 60 seconds.",
          RemoteSettings::humidityLow(), RemoteSettings::humidityHigh());
    }
    if (strncmp(alertId, "SIM-", 4) == 0) {
      const size_t n = strlen(message);
      if (n + 11 < sizeof(message)) { memmove(message + 11, message, n + 1); memcpy(message, "SIMULATED: ", 11); }
    }
    length = snprintf(event.payload, sizeof(event.payload),
        "{\"message_id\":\"%s\",\"node_id\":\"%s\",\"message_type\":\"alert\","
        "\"alert_id\":\"%s\",\"alert_type\":\"%s\",\"severity\":\"%s\","
        "\"event_time\":\"%s\",\"priority\":%d,\"message\":\"%s\",\"clock_quality\":\"%s\",\"event_uptime_ms\":%lu}",
        event.id, Config::nodeId, alertId, index == 0 ? "HIGH_TEMPERATURE" : index == 1 ? "SMOKE" : index == 2 ? "POWER_LOSS" : "HUMIDITY_OUT_OF_RANGE",
        severity, at, priority, message, timestamp ? "utc" : "unknown", static_cast<unsigned long>(millis()));
  } else {
    length = snprintf(event.payload, sizeof(event.payload),
        "{\"message_id\":\"%s\",\"node_id\":\"%s\",\"message_type\":\"resolution\","
        "\"alert_id\":\"%s\",\"event_time\":\"%s\",\"priority\":%d,\"clock_quality\":\"%s\",\"event_uptime_ms\":%lu}",
        event.id, Config::nodeId, alertId, at, priority, timestamp ? "utc" : "unknown", static_cast<unsigned long>(millis()));
    if (index == 1 && length > 0 && length + 20 < static_cast<int>(sizeof(event.payload))) {
      char* end = strrchr(event.payload, '}');
      if (end) { strcpy(end, ",\"manual_reset\":true}"); length = strlen(event.payload); }
    }
  }
  if (length < 0 || length >= static_cast<int>(sizeof(event.payload))) return false;
  ++next.count;
  return true;
}

void transition(unsigned index, unsigned level, int64_t timestamp) {
  const Active& active = journal.active[index];
  // Level 3 is a cooling Warning with the heat safety latch still set.
  // An unconfirmed pending Warning cannot clear a previously confirmed latch.
  if ((active.level == 2 || active.level == 3) && level == 1) return;
  if (observedLevels[index] != level) {
    generated += (observedLevels[index] ? 1 : 0) + (level ? 1 : 0);
    observedLevels[index] = level;
  }
  if (!available || active.level == level) return;
  const unsigned needed = (active.level ? 1 : 0) + (level ? 1 : 0);
  // Half the queue is reserved for priority-1 events. Never evict a committed alert.
  const unsigned limit = index == 1 || index == 2 ? capacity : capacity / 2;
  if (journal.count + needed > limit) {
    ++rejected;
    if (!lastStorageError || millis() - lastStorageError > 10000) {
      Serial.println("Alerts: durable queue full; latest condition will retry, transitions may be missed.");
      lastStorageError = millis();
    }
    return;
  }
  next = journal;
  if (active.level && !append(next, index, false, active.level, active.id, timestamp)) return;
  if (level) {
    char id[65];
    snprintf(id, sizeof(id), "A-%08lx%08lx%08lx%08lx",
        static_cast<unsigned long>(esp_random()), static_cast<unsigned long>(esp_random()),
        static_cast<unsigned long>(esp_random()), static_cast<unsigned long>(esp_random()));
    if (!append(next, index, true, level, id, timestamp)) return;
    snprintf(next.active[index].id, sizeof(next.active[index].id), "%s", id);
    next.active[index].onset = timestamp;
  }
  next.active[index].level = level;
  if (save(next)) { stored += needed; Serial.printf("Alerts: %s transition queued (level %u).\n", index == 0 ? "temperature" : index == 1 ? "smoke" : index == 2 ? "power" : "humidity", level); } else ++rejected;
}
}

namespace NodeAlerts {
void begin() {
  smokeSafety = SmokeSafety(); smokePersisted = false;
  smokeStorage = smokePrefs.begin("cems-smoke", false);
  SmokeSafety saved;
  if (smokeStorage && smokePrefs.getBytesLength("state") == sizeof(saved) &&
      smokePrefs.getBytes("state", &saved, sizeof(saved)) == sizeof(saved) &&
      saved.magic == 0x534d4b31 && memchr(saved.resetId, 0, sizeof(saved.resetId))) {
    smokeSafety = saved; smokePersisted = saved.latched;
  }
  journal = {}; next = {}; receipt = false; waitingId[0] = 0;
  generated = stored = acknowledgedEvents = rejected = 0;
  memset(observedLevels, 0, sizeof(observedLevels));
  available = LittleFS.begin(false); // NEVER format automatically, including mount failure.
  if (!available) { Serial.println("Alerts: LittleFS mount failed; filesystem preserved, local safety continues."); return; }
  journal.version = 4;
  const int loaded = disk.load(&journal, sizeof(journal));
  if (loaded < 0 || (loaded > 0 && (journal.version != 4 || journal.count > capacity ||
      loaded != static_cast<int>(offsetof(Journal, queue) + journal.count * sizeof(Event))))) {
    available = false;
    Serial.println("Alerts: corrupt/incompatible banks preserved; manual recovery required."); return;
  }
  for (unsigned i = 0; loaded > 0 && i < journal.count; ++i) {
    const Event& e = journal.queue[i];
    if (!memchr(e.id, 0, sizeof(e.id)) || !memchr(e.payload, 0, sizeof(e.payload)) ||
        e.priority < 1 || e.priority > 3 || e.deliveryState != 1) {
      available = false; Serial.println("Alerts: invalid stored envelope; banks preserved."); return;
    }
  }
  if (!loaded) {
    // One-time import: keep the original NVS blob untouched until and after commit.
    if (prefs.begin("cems-alerts", false)) {
      static LegacyJournalV3 old; old = {};
      const size_t size = prefs.getBytesLength("journal");
      bool valid = false;
      if (!size) valid = true;
      else if (size == sizeof(LegacyJournalV3)) {
        valid = prefs.getBytes("journal", &old, size) == size && old.version == 3;
      } else if (size == sizeof(LegacyJournalV2)) {
        static LegacyJournalV2 v;
        valid = prefs.getBytes("journal", &v, size) == size && v.version == 2;
        old.count = v.count; memcpy(old.active, v.active, sizeof(v.active)); memcpy(old.queue, v.queue, sizeof(v.queue));
      } else if (size == sizeof(LegacyJournal)) {
        static LegacyJournal v;
        valid = prefs.getBytes("journal", &v, size) == size && v.version == 1;
        old.count = v.count; memcpy(old.active, v.active, sizeof(v.active)); memcpy(old.queue, v.queue, sizeof(v.queue));
      }
      if (!valid || old.count > legacyCapacity) { available = false; prefs.end(); return; }
      journal.count = old.count;
      memcpy(journal.active, old.active, sizeof(old.active));
      for (unsigned i = 0; i < old.count; ++i) {
        memcpy(journal.queue[i].id, old.queue[i].id, sizeof(old.queue[i].id));
        memcpy(journal.queue[i].payload, old.queue[i].payload, sizeof(old.queue[i].payload));
        journal.queue[i].priority = strstr(old.queue[i].payload, "POWER_LOSS") || strstr(old.queue[i].payload, "SMOKE") ? 1 : 2;
      }
      prefs.end();
    } else {
      available = false; Serial.println("Alerts: legacy NVS inspection failed; refusing empty initialization."); return;
    }
    next = journal;
    if (!save(next)) { available = false; return; }
  }
  if (journal.active[1].level) { smokeSafety.latched = true; if (!smokePersisted) saveSmoke(smokeSafety); }
  for (unsigned i = 0; i < 4; ++i) observedLevels[i] = journal.active[i].level;
  Serial.printf("Alerts: %u LittleFS events recovered; capacity=%u priority-1 reserve=%u.\n", journal.count, capacity, capacity / 2);
}

bool temperatureActive() { return journal.active[0].level == 2 || journal.active[0].level == 3; }
void temperatures(bool active, bool healthy, int64_t timestamp, bool pending, bool recovering) {
  // Existing filter supplies pending/recovery Warning and Critical independently of UTC/MQTT.
  if (active || pending || healthy) transition(0, active ? (recovering ? 3 : 2) : pending ? 1 : 0, timestamp);
}

void configurationChanged() {
  humidityTiming = false;
}

void humidity(float value, int64_t timestamp) {
  if (!std::isfinite(value)) { humidityTiming = false; return; }
  const float low = RemoteSettings::humidityLow(), high = RemoteSettings::humidityHigh();
  const unsigned level = value < low || value > high ? 1 : 0;
  const float margin = fminf(2.0f, (high - low) / 4.0f);
  if (!level && (value < low + margin || value > high - margin)) {
    humidityTiming = false; return;
  }
  if (!humidityTiming || humidityCandidate != level) {
    humidityTiming = true; humidityCandidate = level; humiditySince = millis();
  }
  if (millis() - humiditySince >= (level ? 60000u : 10000u)) transition(3, level, timestamp);
}

void gas(bool valid, bool detected, int64_t timestamp) {
  // The validated sensor may recover; the safety/event latch requires manual reset.
  if (valid && detected) smokeSafety.latched = true;
  if (smokeSafety.latched && !smokePersisted) saveSmoke(smokeSafety);
  if (smokeSafety.latched) transition(1, 2, timestamp);
}
bool smokeActive() { return smokeSafety.latched || journal.active[1].level != 0; }
const char* smokeAlertId() { return journal.active[1].level ? journal.active[1].id : nullptr; }
bool smokeResetApplied(const char* id) { return id && smokeSafety.resetId[0] && strcmp(id, smokeSafety.resetId) == 0 && (!smokeAlertId() || strcmp(id, smokeAlertId()) != 0); }
const char* resetSmoke(const char* id, bool confirmedClear, int64_t timestamp) {
  if (smokeResetApplied(id)) return nullptr; // Replay never clears a newer episode.
  if (!id || (smokeAlertId() && strcmp(id, smokeAlertId())) || (!smokeAlertId() && smokeSafety.latched)) return "alert_not_active";
  if (!confirmedClear) return "smoke_not_clear";
  if (!available || !smokeStorage) return "storage_failed";
  SmokeSafety nextSafety = smokeSafety; nextSafety.latched = false;
  snprintf(nextSafety.resetId, sizeof(nextSafety.resetId), "%s", id);
  if (!saveSmoke(nextSafety)) return "storage_failed";
  if (journal.active[1].level) transition(1, 0, timestamp);
  if (journal.active[1].level) { saveSmoke(smokeSafety); return "storage_failed"; }
  smokeSafety = nextSafety;
  return nullptr;
}

void power(bool lost, int64_t timestamp) {
  // The PC817 input has already passed confirmation on both edges.
  // Repeated samples retry failed storage without opening duplicate episodes.
  transition(2, lost ? 2 : 0, timestamp);
}

const char* pending() {
  if (!available || !journal.count) return nullptr;
  // Stable priority selection preserves append order within each class.
  unsigned selected = AlertJournal::select(journal.queue, journal.count);
  portENTER_CRITICAL(&receiptLock);
  // An outstanding receipt must be consumed before changing selection.
  if (receipt.load()) { portEXIT_CRITICAL(&receiptLock); return nullptr; }
  waitingIndex = selected;
  snprintf(waitingId, sizeof(waitingId), "%s", journal.queue[selected].id);
  portEXIT_CRITICAL(&receiptLock);
  return journal.queue[selected].payload;
}

bool accepted(const char* id) {
  portENTER_CRITICAL(&receiptLock);
  const bool matched = id && waitingId[0] && strcmp(id, waitingId) == 0;
  if (matched) receipt = true;
  portEXIT_CRITICAL(&receiptLock);
  return matched;
}

bool queued() { return available && journal.count; }

bool routine(const char* id, const char* payload) {
  ++generated;
  if (!available || journal.count >= capacity / 4 || strlen(id) >= sizeof(Event::id) || strlen(payload) >= sizeof(Event::payload)) {
    ++rejected; return false;
  }
  next = journal;
  auto& e = next.queue[next.count++];
  snprintf(e.id, sizeof(e.id), "%s", id); snprintf(e.payload, sizeof(e.payload), "%s", payload); e.priority = 3;
  if (!save(next)) { ++rejected; return false; }
  ++stored; return true;
}

void simulate(unsigned kind, int64_t timestamp) {
#if CEMS_OBJECTIVE2_SIMULATION
  // Synthetic envelopes only: never mutate sensor state or drive an actuator.
  if (kind < 3) {
    next = journal;
    unsigned index = kind == 0 ? 1 : kind == 1 ? 2 : 0;
    ++generated;
    if (next.count >= (kind < 2 ? capacity : capacity / 2)) { ++rejected; return; }
    char id[65]; snprintf(id, sizeof(id), "SIM-%08lx%08lx%08lx%08lx", (unsigned long)esp_random(), (unsigned long)esp_random(), (unsigned long)esp_random(), (unsigned long)esp_random());
    if (append(next, index, true, 2, id, timestamp)) {
      char* end = strrchr(next.queue[next.count - 1].payload, '}');
      if (end && strlen(next.queue[next.count - 1].payload) + 18 < sizeof(Event::payload))
        strcpy(end, ",\"simulated\":true}");
      if (save(next)) ++stored;
    }
  } else {
    char id[81], payload[640], at[36]; formatTime(timestamp, at, sizeof(at));
    snprintf(id, sizeof(id), "SIM-%08lx%08lx%08lx%08lx", (unsigned long)esp_random(), (unsigned long)esp_random(), (unsigned long)esp_random(), (unsigned long)esp_random());
    snprintf(payload, sizeof(payload), "{\"message_id\":\"%s\",\"node_id\":\"%s\",\"message_type\":\"telemetry\",\"event_time\":\"%s\",\"priority\":3,\"sensor_id\":\"%s\",\"sensor_type\":\"temperature\",\"value\":24.0,\"simulated\":true,\"clock_quality\":\"%s\",\"event_uptime_ms\":%lu}", id, Config::nodeId, at, Config::temperature1Id, timestamp ? "utc" : "unknown", (unsigned long)millis());
    routine(id, payload);
  }
#endif
}

void poll() {
  if (millis() - lastMetrics >= 15000) {
    lastMetrics = millis();
    Serial.printf("Objective2: generated=%lu stored=%lu acked=%lu rejected=%lu queue=%u available=%d\n", (unsigned long)generated, (unsigned long)stored, (unsigned long)acknowledgedEvents, (unsigned long)rejected, journal.count, available);
  }
  if (!receipt.load() || !journal.count) return;
  next = journal;
  --next.count;
  memmove(next.queue + waitingIndex, next.queue + waitingIndex + 1, (next.count - waitingIndex) * sizeof(Event));
  if (!save(next)) return;
  ++acknowledgedEvents;
  portENTER_CRITICAL(&receiptLock);
  waitingId[0] = '\0'; receipt = false;
  portEXIT_CRITICAL(&receiptLock);
  Serial.println("Alerts: backend STORED receipt committed; event removed from LittleFS queue.");
}
}
