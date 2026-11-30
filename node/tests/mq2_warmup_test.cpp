// Exercise the production MQ-2 reader/filter with a fake clock and SPI ADC.
#include <cassert>
#include <iostream>
#include "../EnvironmentalMonitor/Mq2.cpp"

void pollAt(uint32_t time) { testMillis = time; Mq2::poll(); }
void checkWarmup(uint32_t start) {
  testMillis = start;
  Mq2::begin();
  bool detected = true;
  testRaw = 500; // Sustained strong response throughout startup.
  for (uint32_t elapsed = 0; elapsed < Config::MQ2_WARMUP_MS; elapsed += 500) {
    pollAt(start + elapsed);
    assert(!Mq2::smokeAlarm());
    assert(!Mq2::reading(detected) && !detected);
    assert(std::string(Mq2::status()) == "WARMING_UP");
  }
  Mq2::report();
  assert(Serial.output.find("Raw: 500.0") != std::string::npos);
  assert(Serial.output.find("Remaining: 1 s") != std::string::npos);
  pollAt(start + Config::MQ2_WARMUP_MS);
  assert(Mq2::reading(detected) && !detected);
  assert(!Mq2::smokeAlarm()); // Warm-up did not count toward confirmation.
  assert(Serial.output.find("MQ2 READY") != std::string::npos);
  pollAt(start + Config::MQ2_WARMUP_MS + 2999);
  assert(!Mq2::smokeAlarm());
  pollAt(start + Config::MQ2_WARMUP_MS + 3000);
  assert(Mq2::smokeAlarm());
  testRaw = 0; // Fault must preserve the existing detection latch.
  pollAt(start + Config::MQ2_WARMUP_MS + 3500);
  pollAt(start + Config::MQ2_WARMUP_MS + 6500);
  assert(Mq2::smokeAlarm() && !Mq2::reading(detected));
  testRaw = 5; // Valid clean air, above recovery threshold.
  pollAt(start + Config::MQ2_WARMUP_MS + 7000);
  assert(Mq2::smokeAlarm());
  pollAt(start + Config::MQ2_WARMUP_MS + 10000);
  assert(!Mq2::smokeAlarm() && Mq2::reading(detected) && !detected);
}
int main() {
  checkWarmup(0);
  Serial.output.clear();
  checkWarmup(UINT32_MAX - Config::MQ2_WARMUP_MS / 2); // Rollover during warm-up.
  testMillis = 1234;
  Mq2::begin(); // Restart clears an earlier latch and starts a full warm-up.
  testRaw = 0;
  pollAt(1234 + Config::MQ2_WARMUP_MS - 500);
  assert(!Mq2::smokeAlarm());
  testRaw = 5;
  pollAt(1234 + Config::MQ2_WARMUP_MS);
  bool detected = true;
  assert(Mq2::reading(detected) && !detected); // Startup fault not carried over.
  // Manual reset needs a full fresh clean-air window, including after reboot.
  assert(!Mq2::confirmedClear());
  for(uint32_t elapsed=500;elapsed<=3000;elapsed+=500)pollAt(1234+Config::MQ2_WARMUP_MS+elapsed);
  assert(Mq2::confirmedClear());
  testMillis+=Config::gasIntervalMs*2+1;assert(!Mq2::confirmedClear());
  pollAt(testMillis);assert(!Mq2::confirmedClear()); // Gap cannot prove continuous clean air.
  testRaw=500;pollAt(testMillis+500);assert(!Mq2::confirmedClear()); // High response can be pending before detection.
  std::cout << "MQ-2 warm-up, fresh confirmation, clearance, faults, restart and rollover: PASS\n";
}
