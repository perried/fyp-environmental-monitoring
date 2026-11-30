#pragma once
#include <cstdint>
#include <cstdio>
#include <string>
#define HIGH 1
#define LOW 0
#define OUTPUT 1
inline uint32_t testMillis = 0;
inline uint32_t millis() { return testMillis; }
inline void delay(unsigned ms) { testMillis += ms; }
inline void digitalWrite(unsigned, unsigned) {}
inline void pinMode(unsigned, unsigned) {}
struct SerialMock {
  std::string output;
  void print(const char* s) { output += s; }
  void print(float n, int digits) { char b[64]; snprintf(b,sizeof(b),"%.*f",digits,n); output+=b; }
  void println(const char* s) { print(s); output += '\n'; }
  void println(float n, int digits) { print(n,digits); output += '\n'; }
  template<class... T> void printf(const char* fmt, T... args) {
    char b[256]; snprintf(b,sizeof(b),fmt,args...); output+=b;
  }
};
inline SerialMock Serial;
