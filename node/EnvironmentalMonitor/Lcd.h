#pragma once
#include <Arduino.h>

// 20x4 HD44780, PCF8574 mapping retained from the pasted circuit:
// P0=RS, P1=RW, P2=EN, P3=backlight, P4..P7=D4..D7.
class Lcd {
 public:
  bool begin();
  void line(uint8_t row, const char* text);
  bool available() const { return online_; }
 private:
  bool online_ = false;
  void writePort(uint8_t value);
  void nibble(uint8_t value, uint8_t mode);
  void send(uint8_t value, uint8_t mode = 0);
};
