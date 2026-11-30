#pragma once
#include <mqtt_client.h>
namespace MessageSender {
bool begin(esp_mqtt_client_handle_t client);
void connection(bool connected);
// Copy into a priority mailbox without socket work or waiting in the sensor loop.
bool queue(const char* topic, const char* payload, int length, bool urgent = false);
}
