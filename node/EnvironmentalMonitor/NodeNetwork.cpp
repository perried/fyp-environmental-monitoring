#include <Arduino.h>
#include <WiFi.h>
#include "Config.h"
#include "NodeNetwork.h"
#if __has_include("Secrets.h")
#include "Secrets.h"
#else
#error "Copy Secrets.example.h to Secrets.h and configure Wi-Fi credentials."
#endif

namespace {
uint32_t attemptStarted = 0;
uint32_t lastAttemptEnded = 0;
bool connecting = false;
bool wasConnected = false;

void startAttempt() {
  attemptStarted = millis();
  connecting = true;
  Serial.println("Wi-Fi: connecting...");
  WiFi.begin(Secrets::wifiSsid, Secrets::wifiPassword);
}
}

namespace NodeNetwork {
void begin() {
  WiFi.persistent(false);
  WiFi.mode(WIFI_STA);
  if (!WiFi.setSleep(Config::wifiSleepEnabled)) {
    Serial.println("Wi-Fi: could not apply power-saving setting.");
  }
  WiFi.setAutoReconnect(false); // Retry timing is owned by poll().
  startAttempt();
}

void poll() {
  const uint32_t now = millis();
  if (WiFi.status() == WL_CONNECTED) {
    if (!wasConnected) {
      Serial.print("Wi-Fi: connected, IP: ");
      Serial.println(WiFi.localIP());
    }
    wasConnected = true;
    connecting = false;
    return;
  }
  if (wasConnected) {
    wasConnected = false;
    lastAttemptEnded = now;
    Serial.println("Wi-Fi: disconnected; monitoring continues.");
  }
  if (connecting) {
    if (now - attemptStarted >= Config::wifiConnectTimeoutMs) {
      WiFi.disconnect(false, false);
      connecting = false;
      lastAttemptEnded = now;
      Serial.println("Wi-Fi: connection timed out; retry in 5 seconds.");
    }
  } else if (now - lastAttemptEnded >= Config::wifiRetryIntervalMs) {
    startAttempt();
  }
}
}
