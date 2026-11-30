#include <Arduino.h>
#include <WiFi.h>
#include <atomic>
#include <cmath>
#include <cstring>
#include <esp_err.h>
#include <time.h>
#include <sys/time.h>
#include <esp_sntp.h>
#include <esp_system.h>
#include <mqtt_client.h>
#include <cJSON.h>
#include "Config.h"
#include "Secrets.h"
#include "Telemetry.h"
#include "Monitor.h"
#include "NodeAlerts.h"
#include "MessageSender.h"
#include "RemoteSettings.h"
#include "RemoteActuators.h"
#include "SmokeReset.h"

namespace {
struct Reading {
  const char* id;
  const char* type;
  float value = NAN;
  int64_t timestamp = 0;
  int64_t lastQueued = 0;
  uint32_t sampledAt = 0;
};
TemperatureAlarm temperatureState;
int64_t latestTemperatureAlarm = 0;
uint32_t lastTemperatureStatus = 0;
Reading readings[] = {
    {Config::temperature1Id, "temperature"},
    {Config::gas1Id, "smoke"},
    {Config::humidity1Id, "humidity"}};
esp_mqtt_client_handle_t client = nullptr;
std::atomic<bool> clockSynced{false};
std::atomic<bool> connected{false};
std::atomic<uint32_t> acknowledged{0};
bool timeStarted = false;
bool clientStarted = false;
uint32_t lastPublish = 0;
uint32_t lastStatus = 0;
uint32_t lastStartAttempt = 0;
uint64_t sequence = 0;
char bootId[33];
char topic[112];
char receiptTopic[112];
char configTopic[112];
char configAckTopic[112];
char smokeResetTopic[112], smokeResetAckTopic[112];
char timeRequestTopic[112];
char timeResponseTopic[112];
std::atomic<uint32_t> timeRequestNumber{0};
std::atomic<uint32_t> timeRequestSentAt{0};
std::atomic<bool> timeRequestActive{false};
uint32_t lastTimeRequest = 0;
char actuatorTopics[2][112];
char actuatorAckTopics[2][112];
uint32_t lastAlertSend = 0;
std::atomic<uint32_t> reconnectedAt{0};
uint32_t retries = 0;
char lastSentId[81] = {};
std::atomic<bool> justConnected{false};
uint32_t lastOfflineRoutine = 0;
bool wifiWasUp = false;
uint32_t wifiRestoredAt = 0;

void timeSynchronized(struct timeval*) {
  clockSynced = true;
  Serial.println("Clock: synchronized using NTP.");
}

void clockResponse(esp_mqtt_event_handle_t event) {
  if (clockSynced || Config::mqttUseTls || !timeRequestActive || event->retain ||
      event->current_data_offset != 0 || event->data_len != event->total_data_len) return;
  const uint32_t elapsed = millis() - timeRequestSentAt.load();
  if (elapsed > 1500) return; // Stale/backlogged replies cannot set the clock.
  cJSON* data = cJSON_ParseWithLength(event->data, event->data_len);
  const cJSON* version = cJSON_GetObjectItemCaseSensitive(data, "schema_version");
  const cJSON* node = cJSON_GetObjectItemCaseSensitive(data, "node_id");
  const cJSON* request = cJSON_GetObjectItemCaseSensitive(data, "request_id");
  const cJSON* epoch = cJSON_GetObjectItemCaseSensitive(data, "epoch_ms");
  char expected[48];
  snprintf(expected, sizeof(expected), "%s-%lu", bootId, (unsigned long)timeRequestNumber.load());
  if (cJSON_IsNumber(version) && version->valuedouble == 1 &&
      cJSON_IsString(node) && strcmp(node->valuestring, Config::nodeId) == 0 &&
      cJSON_IsString(request) && strcmp(request->valuestring, expected) == 0 &&
      cJSON_IsNumber(epoch) && std::isfinite(epoch->valuedouble) &&
      epoch->valuedouble >= 1704067200000.0 && epoch->valuedouble < 4102444800000.0 &&
      floor(epoch->valuedouble) == epoch->valuedouble) {
    // Local NOC time is the bootstrap authority in the temporary plain MQTT mode.
    const int64_t micros = static_cast<int64_t>(epoch->valuedouble) * 1000 + elapsed * 500;
    timeval now = {};
    now.tv_sec = micros / 1000000;
    now.tv_usec = micros % 1000000;
    if (!clockSynced && settimeofday(&now, nullptr) == 0) {
      clockSynced = true;
      timeRequestActive = false;
      Serial.printf("Clock: synchronized using local MQTT server; round trip %lu ms.\n", (unsigned long)elapsed);
    }
  }
  cJSON_Delete(data);
}

int64_t utcMicros() {
  if (!clockSynced) return 0;
  timeval now;
  gettimeofday(&now, nullptr);
  return static_cast<int64_t>(now.tv_sec) * 1000000 + now.tv_usec;
}

void record(size_t index, float value) {
  readings[index].value = value;
  readings[index].timestamp = utcMicros();
  readings[index].sampledAt = millis();
}

void mqttEvent(void*, esp_event_base_t, int32_t eventId, void* data) {
  auto* event = static_cast<esp_mqtt_event_t*>(data);
  switch (eventId) {
    case MQTT_EVENT_CONNECTED:
      connected = true;
      MessageSender::connection(true);
      justConnected = true;
      esp_mqtt_client_subscribe(client, receiptTopic, 1);
      esp_mqtt_client_subscribe(client, configTopic, 1);
      esp_mqtt_client_subscribe(client, smokeResetTopic, 1);
      if (!Config::mqttUseTls) esp_mqtt_client_subscribe(client, timeResponseTopic, 0);
      for (unsigned i = 0; i < 2; ++i) esp_mqtt_client_subscribe(client, actuatorTopics[i], 1);
      Serial.printf("MQTT: connected using %s, %s.\n",
          Config::mqttUseTls ? "TLS" : "plain TCP",
          Config::mqttUseAuthentication ? "node credentials" : "anonymous access");
      break;
    case MQTT_EVENT_DATA:
      if (event->topic_len == static_cast<int>(strlen(smokeResetTopic)) &&
          memcmp(event->topic, smokeResetTopic, event->topic_len) == 0 &&
          event->current_data_offset == 0 && event->data_len == event->total_data_len) {
        SmokeReset::receive(event->data, event->data_len); break;
      }
      if (event->topic_len == static_cast<int>(strlen(timeResponseTopic)) &&
          memcmp(event->topic, timeResponseTopic, event->topic_len) == 0) {
        clockResponse(event);
        break;
      }
      for (unsigned i = 0; i < 2; ++i) {
        if (event->topic_len == static_cast<int>(strlen(actuatorTopics[i])) &&
            memcmp(event->topic, actuatorTopics[i], event->topic_len) == 0 &&
            event->current_data_offset == 0 && event->data_len == event->total_data_len)
          RemoteActuators::receive(i, event->data, event->data_len);
      }
      if (event->topic_len == static_cast<int>(strlen(configTopic)) &&
          memcmp(event->topic, configTopic, event->topic_len) == 0 &&
          event->current_data_offset == 0 && event->data_len == event->total_data_len) {
        RemoteSettings::receive(event->data, event->data_len);
        break;
      }
      if (event->topic_len == static_cast<int>(strlen(receiptTopic)) &&
          memcmp(event->topic, receiptTopic, event->topic_len) == 0 &&
          event->current_data_offset == 0 && event->data_len == event->total_data_len) {
        cJSON* data = cJSON_ParseWithLength(event->data, event->data_len);
        const cJSON* id = cJSON_GetObjectItemCaseSensitive(data, "message_id");
        const cJSON* result = cJSON_GetObjectItemCaseSensitive(data, "status");
        if (cJSON_IsString(id) && cJSON_IsString(result) && (strcmp(result->valuestring, "stored") == 0 || strcmp(result->valuestring, "STORED") == 0))
        {
          if (NodeAlerts::accepted(id->valuestring)) Serial.printf("Objective2: receipt=%s recovery_to_receipt_ms=%lu\n", id->valuestring,
                        (unsigned long)(millis() - reconnectedAt));
        }
        cJSON_Delete(data);
      }
      break;
    case MQTT_EVENT_DISCONNECTED:
      connected = false;
      timeRequestActive = false;
      MessageSender::connection(false);
      Serial.println("MQTT: disconnected; automatic retry, monitoring continues.");
      break;
    case MQTT_EVENT_PUBLISHED:
      ++acknowledged;
      Serial.printf("MQTT: broker acknowledged packet %d (not a dashboard receipt).\n", event->msg_id);
      break;
    case MQTT_EVENT_ERROR: {
      Serial.printf("MQTT error: Wi-Fi status=%d RSSI=%ld dBm free heap=%lu bytes\n",
          static_cast<int>(WiFi.status()), static_cast<long>(WiFi.RSSI()),
          static_cast<unsigned long>(ESP.getFreeHeap()));
      const auto* error = event->error_handle;
      if (!error) {
        Serial.println("MQTT error: no error details supplied by client.");
        break;
      }
      Serial.printf("MQTT error: type=%d\n", static_cast<int>(error->error_type));
      if (error->error_type == MQTT_ERROR_TYPE_TCP_TRANSPORT) {
        Serial.printf("MQTT error: ESP-TLS=0x%x (%s) TLS-stack=%d certificate-flags=0x%x\n",
            static_cast<unsigned>(error->esp_tls_last_esp_err),
            esp_err_to_name(error->esp_tls_last_esp_err), error->esp_tls_stack_err,
            static_cast<unsigned>(error->esp_tls_cert_verify_flags));
        Serial.printf("MQTT error: socket errno=%d (%s)\n",
            error->esp_transport_sock_errno,
            error->esp_transport_sock_errno ? strerror(error->esp_transport_sock_errno)
                                            : "no socket error recorded");
      } else if (error->error_type == MQTT_ERROR_TYPE_CONNECTION_REFUSED) {
        Serial.printf("MQTT error: broker refused connection, return code=%d\n",
            static_cast<int>(error->connect_return_code));
      }
      break;
    }
    default: break;
  }
}

void startClient() {
  esp_mqtt_client_config_t options = {};
  options.broker.address.hostname = Secrets::mqttHost;
  options.broker.address.port = Secrets::mqttPort;
  options.broker.address.transport = Config::mqttUseTls
      ? MQTT_TRANSPORT_OVER_SSL : MQTT_TRANSPORT_OVER_TCP;
  if (Config::mqttUseTls) {
    options.broker.verification.certificate = Secrets::mqttCa;
  }
  options.credentials.client_id = Config::nodeId;
  if (Config::mqttUseAuthentication) {
    options.credentials.username = Secrets::mqttUsername;
    options.credentials.authentication.password = Secrets::mqttPassword;
  }
  options.session.keepalive = 30;
  options.network.reconnect_timeout_ms = 2000;
  options.network.timeout_ms = Config::mqttNetworkTimeoutMs;
  options.outbox.limit = 8192;
  client = esp_mqtt_client_init(&options);
  if (!client) {
    Serial.println("MQTT: could not allocate client; will retry.");
    return;
  }
  if (esp_mqtt_client_register_event(client, MQTT_EVENT_ANY, mqttEvent, nullptr) != ESP_OK ||
      esp_mqtt_client_start(client) != ESP_OK) {
    Serial.println("MQTT: could not start client; will retry.");
    esp_mqtt_client_destroy(client);
    client = nullptr;
    return;
  }
  if (!MessageSender::begin(client)) {
    esp_mqtt_client_stop(client); esp_mqtt_client_destroy(client); client = nullptr;
    connected = false; MessageSender::connection(false);
    Serial.println("MQTT: send worker allocation failed; will retry."); return;
  }
  clientStarted = true;
}

bool enqueue(const Reading* reading, int64_t timestamp) {
  const time_t seconds = timestamp / 1000000;
  tm utc;
  gmtime_r(&seconds, &utc);
  char date[24], eventTime[36], messageId[81], payload[1024];
  strftime(date, sizeof(date), "%Y-%m-%dT%H:%M:%S", &utc);
  snprintf(eventTime, sizeof(eventTime), "%s.%06ldZ", date,
           static_cast<long>(timestamp % 1000000));
  snprintf(messageId, sizeof(messageId), "%s-%s-%llu", Config::nodeId, bootId,
           static_cast<unsigned long long>(++sequence));
  int length;
  if (reading) {
    length = snprintf(payload, sizeof(payload),
        "{\"message_id\":\"%s\",\"node_id\":\"%s\",\"message_type\":\"telemetry\","
        "\"event_time\":\"%s\",\"priority\":3,\"aggregation_method\":\"raw\","
        "\"sensor_id\":\"%s\",\"sensor_type\":\"%s\",\"value\":%.3f}",
        messageId, Config::nodeId, eventTime, reading->id, reading->type, reading->value);
  } else {
    char raw[24], filtered[24];
    if (std::isfinite(temperatureState.raw)) snprintf(raw, sizeof(raw), "%.3f", temperatureState.raw);
    else snprintf(raw, sizeof(raw), "null");
    if (std::isfinite(temperatureState.filtered)) snprintf(filtered, sizeof(filtered), "%.3f", temperatureState.filtered);
    else snprintf(filtered, sizeof(filtered), "null");
    length = snprintf(payload, sizeof(payload),
        "{\"message_id\":\"%s\",\"node_id\":\"%s\",\"message_type\":\"heartbeat\","
        "\"event_time\":\"%s\",\"priority\":3,\"temperature_state\":{"
        "\"raw_c\":%s,\"filtered_c\":%s,\"status\":\"%s\",\"active\":%s,"
        "\"fan_on\":%s,\"severity\":\"%s\",\"last_alarm_epoch\":%lld}}",
        messageId, Config::nodeId, eventTime, raw, filtered, temperatureState.status(),
        temperatureState.active ? "true" : "false", RemoteActuators::fanOn() ? "true" : "false",
        temperatureState.severity(),
        static_cast<long long>(latestTemperatureAlarm));
  }
  if (length < 0 || length >= static_cast<int>(sizeof(payload))) return false;
  // Copies into the bounded sender mailbox. Socket/TLS work runs in its
  // worker task. Durable alerts use application receipts independently of QoS.
  if (!connected && reading) return NodeAlerts::routine(messageId, payload);
  if (!MessageSender::queue(topic, payload, length)) {
    Serial.println("MQTT: outbox full or enqueue failed; sample not queued.");
    return false;
  }
  return true;
}
}

namespace Telemetry {
void begin() {
  snprintf(bootId, sizeof(bootId), "%08lx%08lx%08lx%08lx",
      static_cast<unsigned long>(esp_random()), static_cast<unsigned long>(esp_random()),
      static_cast<unsigned long>(esp_random()), static_cast<unsigned long>(esp_random()));
  snprintf(topic, sizeof(topic), "cems/%s/messages", Config::nodeId);
  snprintf(receiptTopic, sizeof(receiptTopic), "cems/%s/receipts", Config::nodeId);
  snprintf(configTopic, sizeof(configTopic), "cems/%s/config", Config::nodeId);
  snprintf(configAckTopic, sizeof(configAckTopic), "cems/%s/config/ack", Config::nodeId);
  snprintf(timeRequestTopic, sizeof(timeRequestTopic), "cems/%s/time/request", Config::nodeId);
  snprintf(timeResponseTopic, sizeof(timeResponseTopic), "cems/%s/time/response", Config::nodeId);
  snprintf(smokeResetTopic, sizeof(smokeResetTopic), "cems/%s/smoke/reset/set", Config::nodeId);
  snprintf(smokeResetAckTopic, sizeof(smokeResetAckTopic), "cems/%s/smoke/reset/ack", Config::nodeId);
  RemoteSettings::begin();
  for (unsigned i = 0; i < 2; ++i) {
    const char* name = i == 0 ? "fan" : "buzzer";
    snprintf(actuatorTopics[i], sizeof(actuatorTopics[i]), "cems/%s/actuators/%s/set", Config::nodeId, name);
    snprintf(actuatorAckTopics[i], sizeof(actuatorAckTopics[i]), "cems/%s/actuators/%s/ack", Config::nodeId, name);
  }
  RemoteActuators::begin();
  NodeAlerts::begin();
  SmokeReset::begin();
  temperatureState.active = NodeAlerts::temperatureActive();
  lastPublish = millis();
}

void temperatures(const TemperatureAlarm& alarm) {
  if (alarm.active && !temperatureState.active) latestTemperatureAlarm = utcMicros() / 1000000;
  temperatureState = alarm;
  record(0, alarm.raw);
  NodeAlerts::temperatures(alarm.active, !alarm.fault && alarm.count == 5, utcMicros(), alarm.pending, alarm.warningRecovery());
}

void humidities(float value) {
  record(2, MonitorState::validHumidity(value));
  NodeAlerts::humidity(MonitorState::validHumidity(value), utcMicros());
}
void power(bool lost) {
  NodeAlerts::power(lost, utcMicros());
}
void gas(bool valid, bool detected) {
  record(1, valid ? (detected ? 1.0f : 0.0f) : NAN);
  NodeAlerts::gas(valid, detected, utcMicros());
}

void poll() {
  const uint32_t now = millis();
  if (WiFi.status() == WL_CONNECTED && !wifiWasUp) {
    wifiRestoredAt = now;
    Serial.printf("Objective2: Wi-Fi restored uptime_ms=%lu\n", (unsigned long)now);
  }
  wifiWasUp = WiFi.status() == WL_CONNECTED;
  NodeAlerts::poll();
  RemoteSettings::poll();
  RemoteActuators::poll();
  SmokeReset::poll();
  if (WiFi.status() == WL_CONNECTED && !timeStarted) {
    sntp_set_time_sync_notification_cb(timeSynchronized);
    configTime(0, 0, Config::ntpServer1, Config::ntpServer2);
    timeStarted = true;
    Serial.println("MQTT: waiting for UTC synchronization before publishing.");
  }
  if (WiFi.status() == WL_CONNECTED && (clockSynced || !Config::mqttUseTls) && !clientStarted &&
      (!lastStartAttempt || now - lastStartAttempt >= 10000)) {
    lastStartAttempt = now;
    startClient();
  }
  if (now - lastStatus >= 15000) {
    lastStatus = now;
    Serial.printf("MQTT: Wi-Fi=%s UTC=%s broker=%s acknowledged=%lu\n",
        WiFi.status() == WL_CONNECTED ? "UP" : "DOWN", clockSynced ? "READY" : "WAITING",
        connected ? "UP" : "DOWN", static_cast<unsigned long>(acknowledged.load()));
  }
#if CEMS_OBJECTIVE2_SIMULATION
  if (Serial.available()) {
    const int command = Serial.read();
    if (command >= '1' && command <= '4') NodeAlerts::simulate(command - '1', utcMicros());
  }
#endif
  if (justConnected.exchange(false)) {
    reconnectedAt = now; lastSentId[0] = 0; lastAlertSend = now - 2000;
    Serial.printf("Objective2: broker restored uptime_ms=%lu\n", (unsigned long)now);
  }
  // Sparse offline routine capture prevents unbounded flash wear. Alerts are never sampled/coalesced.
  if (!connected && clockSynced && now - lastOfflineRoutine >= 60000) {
    lastOfflineRoutine = now;
    if (std::isfinite(readings[0].value) && now - readings[0].sampledAt < 6000)
      enqueue(&readings[0], readings[0].timestamp);
  }
  if (!connected) return;
  if (!clockSynced && !Config::mqttUseTls && (!lastTimeRequest || now - lastTimeRequest >= 5000)) {
    lastTimeRequest = now;
    const uint32_t number = ++timeRequestNumber;
    char request[160];
    const int length = snprintf(request, sizeof(request),
        "{\"schema_version\":1,\"node_id\":\"%s\",\"request_id\":\"%s-%lu\"}",
        Config::nodeId, bootId, (unsigned long)number);
    timeRequestSentAt = now;
    timeRequestActive = true;
    if (!MessageSender::queue(timeRequestTopic, request, length)) timeRequestActive = false;
  }
  // A new highest-priority ID sends immediately; unchanged IDs retry every 2 s.
  if (const char* pending = NodeAlerts::pending()) {
    cJSON* envelope = cJSON_Parse(pending);
    const cJSON* id = cJSON_GetObjectItemCaseSensitive(envelope, "message_id");
    if (cJSON_IsString(id) && (strcmp(lastSentId, id->valuestring) || now - lastAlertSend >= 2000)) {
      // QoS 0 here avoids a second FIFO MQTT outbox defeating priority after reconnect.
      // Reliability is supplied by the durable journal and application STORED receipts.
      if (MessageSender::queue(topic, pending, strlen(pending), true)) {
        if (!strcmp(lastSentId, id->valuestring)) ++retries;
        snprintf(lastSentId, sizeof(lastSentId), "%s", id->valuestring);
        lastAlertSend = now;
        Serial.printf("Objective2: sent=%s recovery_elapsed_ms=%lu retries=%lu\n", lastSentId,
          (unsigned long)(now - reconnectedAt), (unsigned long)retries);
      }
    }
    cJSON_Delete(envelope);
    return; // Fully drain durable priority classes before live routine telemetry.
  }
  if (NodeAlerts::queued() || !clockSynced) return;
  if (const char* ack = SmokeReset::acknowledgment()) {
    if (MessageSender::queue(smokeResetAckTopic, ack, strlen(ack))) SmokeReset::acknowledgmentQueued();
  }
  for (unsigned i = 0; i < 2; ++i) {
    if (const char* ack = RemoteActuators::acknowledgment(i)) {
      if (MessageSender::queue(actuatorAckTopics[i], ack, strlen(ack)))
        RemoteActuators::acknowledgmentQueued(i);
    }
  }
  if (const char* ack = RemoteSettings::acknowledgment()) {
    if (MessageSender::queue(configAckTopic, ack, strlen(ack)))
      RemoteSettings::acknowledgmentQueued();
  }

  // Retry journal synchronization even when UTC first becomes available between samples.
  NodeAlerts::temperatures(temperatureState.active,
      !temperatureState.fault && temperatureState.count == 5, utcMicros(), temperatureState.pending, temperatureState.warningRecovery());
  if (now - lastTemperatureStatus >= Config::temperatureIntervalMs) {
    lastTemperatureStatus = now;
    enqueue(nullptr, readings[0].timestamp ? readings[0].timestamp : utcMicros());
  }
  if (now - lastPublish < Config::publishIntervalMs) return;
  lastPublish = now;
  unsigned queued = 0;
  for (auto& reading : readings) {
    if (!std::isfinite(reading.value) || !reading.timestamp ||
        reading.timestamp <= reading.lastQueued || now - reading.sampledAt > 6000) continue;
    if (enqueue(&reading, reading.timestamp)) {
      reading.lastQueued = reading.timestamp;
      ++queued;
    }
  }

  Serial.printf("MQTT: queued %u/%u sensor readings on %s\n", queued,
      static_cast<unsigned>(sizeof(readings) / sizeof(readings[0])), topic);
}
int64_t utcSeconds() { return utcMicros() / 1000000; }
}
