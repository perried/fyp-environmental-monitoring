#pragma once
#include <cmath>
#include <stdint.h>

// No Arduino/network dependency: the evaluation runner executes this exact code.
struct TemperatureAlarm {
  float raw = NAN, filtered = NAN;
  bool active = false, fault = true, pending = false;
  float samples[5] = {};
  unsigned count = 0, cursor = 0;
  uint32_t since = 0, lastSample = 0;
  float previousLimit = NAN;
  bool recovering = false, sampled = false;

  void sample(float value, uint32_t now, float limit, float margin = 1.0f,
              uint32_t confirmMs = 10000, uint32_t clearMs = 10000) {
    // A prolonged sampling gap breaks evidence of continuous exposure.
    const bool gap = sampled && uint32_t(now - lastSample) > 4000;
    sampled = true; lastSample = now;
    if (gap) { count = cursor = 0; pending = recovering = false; }
    if (limit != previousLimit) {
      pending = recovering = false; previousLimit = limit;
    }
    raw = std::isfinite(value) && value >= -40 && value <= 80 ? value : NAN;
    fault = !std::isfinite(raw);
    if (fault) {
      // Never recover on missing data, or reuse pre-fault samples as fresh proof.
      pending = recovering = false; count = cursor = 0; filtered = NAN; return;
    }
    samples[cursor] = raw; cursor = (cursor + 1) % 5;
    if (count < 5) ++count;
    float sorted[5];
    for (unsigned i = 0; i < count; ++i) sorted[i] = samples[i];
    for (unsigned i = 1; i < count; ++i)
      for (unsigned j = i; j > 0 && sorted[j] < sorted[j-1]; --j) {
        const float swap = sorted[j]; sorted[j] = sorted[j-1]; sorted[j-1] = swap;
      }
    filtered = count % 2 ? sorted[count/2] : (sorted[count/2-1] + sorted[count/2])/2;
    if (count < 5) { pending = recovering = false; return; }
    if (!active) {
      if (filtered > limit) {
        if (!pending) { pending = true; since = now; }
        if (uint32_t(now - since) >= confirmMs) { active = true; pending = false; }
      } else pending = false;
    } else {
      if (filtered <= limit - margin) {
        if (!recovering) { recovering = true; since = now; }
        if (uint32_t(now - since) >= clearMs) { active = false; recovering = false; }
      } else recovering = false;
    }
  }
  // Severity may fall during cooling while the original safety latch stays set.
  bool warningRecovery() const {
    return active && !fault && count == 5 && filtered <= previousLimit;
  }
  const char* severity() const {
    return active ? (warningRecovery() ? "WARNING" : "CRITICAL") :
        fault || pending ? "WARNING" : "NONE";
  }
  const char* status() const {
    return fault ? "SENSOR_FAULT" : active ? (warningRecovery() ? "RECOVERING" : "ALARM") : pending ? "PENDING" : count < 5 ? "WARMUP" : "NORMAL";
  }
  bool fan(bool onFault) const { return active || (fault && onFault); }
};
