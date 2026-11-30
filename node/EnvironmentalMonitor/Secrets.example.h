#pragma once

// Copy to Secrets.h and enter local credentials. Secrets.h is ignored by Git.
namespace Secrets {
constexpr char wifiSsid[] = "YOUR_2_4_GHZ_WIFI_NAME";
constexpr char wifiPassword[] = "YOUR_WIFI_PASSWORD";
constexpr char mqttHost[] = "192.168.137.1"; // Laptop hotspot; verify on your laptop.
constexpr unsigned mqttPort = 1883;
// Used only when authentication/TLS are enabled in Config.h.
constexpr char mqttUsername[] = "YOUR_NODE_USERNAME";
constexpr char mqttPassword[] = "YOUR_NODE_PASSWORD";
constexpr char mqttCa[] = R"PEM(-----BEGIN CERTIFICATE-----
PASTE_YOUR_BROKER_CA_CERTIFICATE_HERE
-----END CERTIFICATE-----
)PEM";
}
