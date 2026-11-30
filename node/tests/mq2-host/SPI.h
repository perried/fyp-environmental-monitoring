#pragma once
#include "Arduino.h"
#define MSBFIRST 1
#define SPI_MODE0 0
struct SPISettings { SPISettings(int, int, int) {} };
inline uint16_t testRaw = 500;
struct SpiMock {
  unsigned phase = 0;
  void begin(unsigned, unsigned, unsigned, unsigned) {}
  void beginTransaction(SPISettings) { phase = 0; }
  uint8_t transfer(uint8_t) {
    ++phase;
    return phase == 2 ? (testRaw >> 8) & 3 : phase == 3 ? testRaw & 255 : 0;
  }
  void endTransaction() {}
};
inline SpiMock SPI;
