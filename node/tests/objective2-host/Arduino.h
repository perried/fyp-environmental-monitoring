#pragma once
#include <cstdint>
#include <cstdio>
#include <cstdarg>
#include <cstring>
#define HIGH 1
#define LOW 0
#define OUTPUT 1
inline int testPinValues[64] = {};
inline void digitalWrite(unsigned pin,unsigned value) { if(pin<64)testPinValues[pin]=value; }
inline void pinMode(unsigned,unsigned) {}
#define portMUX_INITIALIZER_UNLOCKED 0
using portMUX_TYPE = int;
#define portENTER_CRITICAL(x) ((void)0)
#define portEXIT_CRITICAL(x) ((void)0)
inline uint32_t testMillis = 1000;
inline uint32_t millis() { return testMillis; }
struct SerialMock {
 void println(const char*) {}
 void printf(const char*, ...) {}
};
inline SerialMock Serial;
#include <ctime>
inline tm* gmtime_r(const time_t* value, tm* out) { *out=*std::gmtime(value);return out; }
