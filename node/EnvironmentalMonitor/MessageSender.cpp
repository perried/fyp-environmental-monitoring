#include <Arduino.h>
#include <atomic>
#include <cstring>
#include <freertos/FreeRTOS.h>
#include <freertos/queue.h>
#include <freertos/task.h>
#include "MessageSender.h"
namespace {
struct Frame { char topic[112]; char payload[1024]; int length; uint32_t epoch; };
QueueHandle_t mailbox = nullptr, routineMailbox = nullptr;
esp_mqtt_client_handle_t transport = nullptr;
std::atomic<bool> online{false};
std::atomic<uint32_t> epoch{0};
void worker(void*) {
  Frame frame;
  for (;;) {
    if (xQueueReceive(mailbox, &frame, 0) != pdTRUE &&
        xQueueReceive(routineMailbox, &frame, pdMS_TO_TICKS(10)) != pdTRUE) continue;
    if (!online.load() || frame.epoch != epoch.load()) continue;
    // QoS 0 bypasses MQTT's retransmission FIFO. Only LittleFS owns alert retries.
    // Socket waits are confined to this task, never the sensor/actuator loop.
    if (esp_mqtt_client_publish(transport, frame.topic, frame.payload, frame.length, 0, 0) < 0)
      Serial.println("Objective2: transport send failed; durable event remains pending.");
  }
}
}
namespace MessageSender {
bool begin(esp_mqtt_client_handle_t client) {
  if (mailbox) return true;
  transport = client;
  mailbox = xQueueCreate(1, sizeof(Frame));
  routineMailbox = xQueueCreate(8, sizeof(Frame));
  if (!mailbox || !routineMailbox) {
    if (mailbox) vQueueDelete(mailbox);
    if (routineMailbox) vQueueDelete(routineMailbox);
    mailbox = routineMailbox = nullptr; return false;
  }
  if (xTaskCreate(worker, "cems-send", 6144, nullptr, 1, nullptr) != pdPASS) {
    vQueueDelete(mailbox); vQueueDelete(routineMailbox); mailbox = routineMailbox = nullptr; return false;
  }
  return true;
}
void connection(bool connected) { online = false; ++epoch; online = connected; }
bool queue(const char* topic, const char* payload, int length, bool urgent) {
  if (!mailbox || !online.load() || !topic || !payload || length < 0 ||
      length >= 1024 || strlen(topic) >= 112) return false;
  Frame frame;
  snprintf(frame.topic, sizeof(frame.topic), "%s", topic);
  memcpy(frame.payload, payload, length); frame.payload[length] = 0;
  frame.length = length; frame.epoch = epoch.load();
  return (urgent ? xQueueOverwrite(mailbox, &frame) : xQueueSend(routineMailbox, &frame, 0)) == pdTRUE;
}
}
