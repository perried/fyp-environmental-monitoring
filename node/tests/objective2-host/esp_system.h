#pragma once
#include <cstdint>
inline uint32_t esp_random() { static uint32_t n=1234567; n ^= n<<13; n ^= n>>17; n ^= n<<5; return n; }
