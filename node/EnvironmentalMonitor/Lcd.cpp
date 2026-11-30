#include "Lcd.h"
#include "Config.h"
#include <Wire.h>

void Lcd::writePort(uint8_t value) {
  if (!online_) return;
  Wire.beginTransmission(Config::lcdAddress);
  Wire.write(value);
  if (Wire.endTransmission() != 0) online_ = false;
}

void Lcd::nibble(uint8_t value, uint8_t mode) {
  const uint8_t data = (value << 4) | mode | 0x08;
  writePort(data | 0x04);
  delayMicroseconds(1);
  writePort(data & ~0x04);
  delayMicroseconds(50);
}

void Lcd::send(uint8_t value, uint8_t mode) {
  nibble(value >> 4, mode);
  nibble(value & 0x0F, mode);
}

bool Lcd::begin() {
  Wire.beginTransmission(Config::lcdAddress);
  online_ = Wire.endTransmission() == 0;
  if (!online_) return false;
  delay(50);
  nibble(3, 0); delayMicroseconds(4500);
  nibble(3, 0); delayMicroseconds(4500);
  nibble(3, 0); delayMicroseconds(150);
  nibble(2, 0);
  send(0x28);
  send(0x0C);
  send(0x06);
  send(0x01);
  delay(2);
  return online_;
}

void Lcd::line(uint8_t row, const char* text) {
  if (!online_ || row >= 4) return;
  constexpr uint8_t offsets[] = {0x00, 0x40, 0x14, 0x54};
  send(0x80 | offsets[row]);
  // Always overwrite the whole row to remove remnants of longer messages.
  for (uint8_t col = 0; col < 20 && online_; ++col) {
    send(*text ? *text++ : ' ', 1);
  }
}
