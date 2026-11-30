#include <Arduino.h>
#include <Preferences.h>
#include <cJSON.h>
#include <cmath>
#include <cstring>
#include "Config.h"
#include "NodeAlerts.h"
#include "RemoteSettings.h"

namespace {
struct Settings {
  uint32_t magic;
  uint32_t revision;
  float temperature, low, high;
};
constexpr uint32_t magic = 0x43454d31;
Settings current{magic, 0, 27.0f, 40.0f, 55.0f};
Preferences prefs;
bool available = false;
portMUX_TYPE lock = portMUX_INITIALIZER_UNLOCKED;
char mailbox[512] = {};
bool waiting = false;
char ack[384] = {};

bool valid(float temperature, float low, float high) {
  return std::isfinite(temperature) && temperature >= -40 && temperature <= 80 &&
      std::isfinite(low) && std::isfinite(high) && low >= 0 && high <= 100 && low < high;
}
void reply(uint32_t revision, const char* error = nullptr) {
  snprintf(ack, sizeof(ack),
      "{\"schema_version\":1,\"node_id\":\"%s\",\"revision\":%lu,\"status\":\"%s\","
      "\"temperature\":%.6f,\"humidity_low\":%.6f,\"humidity_high\":%.6f,\"error\":\"%s\"}",
      Config::nodeId, static_cast<unsigned long>(revision), error ? "rejected" : "applied",
      current.temperature, current.low, current.high, error ? error : "");
}
}

namespace RemoteSettings {
void begin() {
  available = prefs.begin("cems-config", false);
  Settings saved{};
  if (available && prefs.getBytesLength("settings") == sizeof(saved) &&
      prefs.getBytes("settings", &saved, sizeof(saved)) == sizeof(saved) &&
      saved.magic == magic && saved.revision <= 2147483647 && valid(saved.temperature, saved.low, saved.high)) {
    current = saved;
  }
  Serial.printf("Settings: revision %lu, temperature %.1f C, humidity %.1f-%.1f %%RH.\n",
      static_cast<unsigned long>(current.revision), current.temperature, current.low, current.high);
}
void receive(const char* data, size_t length) {
  if (!length || length >= sizeof(mailbox)) return;
  portENTER_CRITICAL(&lock);
  memcpy(mailbox, data, length);
  mailbox[length] = '\0';
  waiting = true;
  portEXIT_CRITICAL(&lock);
}
void poll() {
  char input[sizeof(mailbox)];
  portENTER_CRITICAL(&lock);
  const bool ready = waiting;
  if (ready) { memcpy(input, mailbox, sizeof(input)); waiting = false; }
  portEXIT_CRITICAL(&lock);
  if (!ready) return;
  cJSON* root = cJSON_Parse(input);
  const cJSON* node = cJSON_GetObjectItemCaseSensitive(root, "node_id");
  const cJSON* version = cJSON_GetObjectItemCaseSensitive(root, "schema_version");
  const cJSON* revision = cJSON_GetObjectItemCaseSensitive(root, "revision");
  const cJSON* temperature = cJSON_GetObjectItemCaseSensitive(root, "temperature");
  const cJSON* low = cJSON_GetObjectItemCaseSensitive(root, "humidity_low");
  const cJSON* high = cJSON_GetObjectItemCaseSensitive(root, "humidity_high");
  if (!cJSON_IsString(node) || strcmp(node->valuestring, Config::nodeId) != 0 ||
      !cJSON_IsNumber(version) || version->valuedouble != 1 ||
      !cJSON_IsNumber(revision) || !std::isfinite(revision->valuedouble) ||
      revision->valuedouble < 1 || revision->valuedouble > 2147483647 ||
      floor(revision->valuedouble) != revision->valuedouble) {
    Serial.println("Settings: rejected malformed identity/version/revision.");
    cJSON_Delete(root); return;
  }
  const uint32_t rev = static_cast<uint32_t>(revision->valuedouble);
  if (!cJSON_IsNumber(temperature) || !cJSON_IsNumber(low) || !cJSON_IsNumber(high) ||
      !valid(temperature->valuedouble, low->valuedouble, high->valuedouble)) {
    reply(rev, "invalid_limits");
  } else if (rev < current.revision) {
    reply(rev, "stale_revision");
  } else if (rev == current.revision) {
    reply(rev, current.temperature == static_cast<float>(temperature->valuedouble) &&
        current.low == static_cast<float>(low->valuedouble) && current.high == static_cast<float>(high->valuedouble)
        ? nullptr : "revision_conflict");
  } else {
    Settings next{magic, rev, static_cast<float>(temperature->valuedouble),
        static_cast<float>(low->valuedouble), static_cast<float>(high->valuedouble)};
    if (!available || prefs.putBytes("settings", &next, sizeof(next)) != sizeof(next)) {
      reply(rev, "storage_failed");
    } else {
      current = next;
      NodeAlerts::configurationChanged();
      reply(rev);
      Serial.printf("Settings: applied and persisted revision %lu.\n", static_cast<unsigned long>(rev));
    }
  }
  cJSON_Delete(root);
}
float temperature() { return current.temperature; }
float humidityLow() { return current.low; }
float humidityHigh() { return current.high; }
const char* acknowledgment() { return ack[0] ? ack : nullptr; }
void acknowledgmentQueued() { ack[0] = '\0'; }
}
