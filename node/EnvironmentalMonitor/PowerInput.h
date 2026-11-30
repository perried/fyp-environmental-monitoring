#pragma once
#include <stdint.h>

// Both edges (including the initial state) must survive the confirmation time.
struct PowerInput {
  bool started = false;
  bool candidate = false;
  bool known = false;
  bool lost = false;
  uint32_t since = 0;

  bool sample(bool rawLost, uint32_t now, uint32_t confirmMs) {
    if (!started || rawLost != candidate) {
      started = true;
      candidate = rawLost;
      since = now;
    }
    if (uint32_t(now - since) < confirmMs || (known && lost == candidate)) return false;
    known = true;
    lost = candidate;
    return true;
  }
};
