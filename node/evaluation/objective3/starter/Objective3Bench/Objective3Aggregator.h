#ifndef CEMS_OBJECTIVE3_AGGREGATOR_H
#define CEMS_OBJECTIVE3_AGGREGATOR_H

// Stand-alone Objective 3 telemetry experiment module (C++11 / Arduino ESP32).
// IMPORTANT: Ordinary telemetry only. Never route safety alerts through aggregation.
#include <stdint.h>
#include <stddef.h>
#include <stdio.h>
#include <math.h>

namespace cems_p3 {

enum Mode { RAW = 0, AGG60 = 1, AGG300 = 2 };
inline const char* modeName(Mode m) {
  return m == RAW ? "raw" : (m == AGG60 ? "agg60" : "agg300");
}

struct Emission {
  Mode mode;
  uint32_t startMs;
  uint32_t endMs;              // for aggregates: exclusive end of time window
  uint16_t samples;
  float tempMin, tempMax, tempAvg;
  float humidityMin, humidityMax, humidityAvg;
};

typedef void (*EmissionSink)(const Emission&, void*);

class Window {
 public:
  explicit Window(uint32_t durationMs, Mode m)
      : duration_(durationMs), mode_(m), start_(0), initialized_(false), count_(0),
        tMin_(0), tMax_(0), tSum_(0), hMin_(0), hMax_(0), hSum_(0) {}

  void advance(uint32_t nowMs, EmissionSink sink, void* ctx) {
    if (!initialized_) { start_ = nowMs; initialized_ = true; }
    // Rolling relative windows. Unsigned subtraction is safe across millis rollover
    // for window lengths of 60s and 300s.
    while (uint32_t(nowMs - start_) >= duration_) {
      emit(sink, ctx);
      start_ += duration_;
      clear();
    }
  }

  void add(float tempC, float rhPct) {
    if (count_ == 0) {
      tMin_ = tMax_ = tempC;
      hMin_ = hMax_ = rhPct;
    } else {
      if (tempC < tMin_) tMin_ = tempC;
      if (tempC > tMax_) tMax_ = tempC;
      if (rhPct < hMin_) hMin_ = rhPct;
      if (rhPct > hMax_) hMax_ = rhPct;
    }
    ++count_;
    tSum_ += tempC;
    hSum_ += rhPct;
  }

 private:
  void clear() { count_ = 0; tSum_ = 0; hSum_ = 0; }
  void emit(EmissionSink sink, void* ctx) const {
    if (count_ == 0 || sink == NULL) return; // no fictitious readings
    Emission e;
    e.mode = mode_; e.startMs = start_; e.endMs = start_ + duration_;
    e.samples = count_;
    e.tempMin = tMin_; e.tempMax = tMax_; e.tempAvg = float(tSum_ / count_);
    e.humidityMin = hMin_; e.humidityMax = hMax_;
    e.humidityAvg = float(hSum_ / count_);
    sink(e, ctx);
  }

  uint32_t duration_;
  Mode mode_;
  uint32_t start_;
  bool initialized_;
  uint16_t count_;
  float tMin_, tMax_;
  double tSum_;
  float hMin_, hMax_;
  double hSum_;
};

class Aggregator {
 public:
  Aggregator() : sixty_(60000UL, AGG60), threeHundred_(300000UL, AGG300) {}

  // Time values MUST be monotonic elapsed milliseconds from test start.
  // Call at the same sampling cadence for all three modes.
  void onSample(uint32_t atMs, float tempC, float humidityPct,
                EmissionSink sink, void* ctx) {
    advance(atMs, sink, ctx); // flush completed windows first
    if (!isfinite(tempC) || !isfinite(humidityPct)) return;
    Emission r;
    r.mode = RAW; r.startMs = r.endMs = atMs; r.samples = 1;
    r.tempMin = r.tempMax = r.tempAvg = tempC;
    r.humidityMin = r.humidityMax = r.humidityAvg = humidityPct;
    if (sink != NULL) sink(r, ctx);
    sixty_.add(tempC, humidityPct);
    threeHundred_.add(tempC, humidityPct);
  }

  // Call after final sample to close the last full windows.
  void advance(uint32_t atMs, EmissionSink sink, void* ctx) {
    sixty_.advance(atMs, sink, ctx);
    threeHundred_.advance(atMs, sink, ctx);
  }

 private:
  Window sixty_;
  Window threeHundred_;
};

// Same serializer for host measurements and ESP32 transmissions.
// Returns 0 when output buffer is too short.
inline size_t encodeJson(const Emission& e, const char* node,
                         char* buffer, size_t bufferSize) {
  if (buffer == NULL || bufferSize == 0 || node == NULL) return 0;
  int n;
  if (e.mode == RAW) {
    n = snprintf(buffer, bufferSize,
      "{\"node\":\"%s\",\"mode\":\"raw\",\"at_ms\":%lu,\"temp\":%.3f,\"humidity\":%.3f}",
      node, (unsigned long)e.startMs, e.tempAvg, e.humidityAvg);
  } else {
    n = snprintf(buffer, bufferSize,
      "{\"node\":\"%s\",\"mode\":\"%s\",\"start_ms\":%lu,\"end_ms\":%lu,"
      "\"n\":%u,\"t_min\":%.3f,\"t_max\":%.3f,\"t_avg\":%.3f,"
      "\"h_min\":%.3f,\"h_max\":%.3f,\"h_avg\":%.3f}",
      node, modeName(e.mode), (unsigned long)e.startMs,
      (unsigned long)e.endMs, (unsigned)e.samples,
      e.tempMin, e.tempMax, e.tempAvg,
      e.humidityMin, e.humidityMax, e.humidityAvg);
  }
  if (n < 0 || (size_t)n >= bufferSize) return 0;
  return (size_t)n;
}

inline size_t mqttQoS0Bytes(size_t topicLen, size_t payloadLen) {
  // MQTT 3.1.1 publish frame length (QoS 0, no-retain), excludes TCP/IP/Wi-Fi.
  size_t remaining = 2 + topicLen + payloadLen;
  size_t varint = 1;
  for (size_t x = remaining; x >= 128; x /= 128) ++varint;
  return 1 + varint + remaining;  // fixed header byte + Remaining Length
}

} // namespace cems_p3
#endif
