#pragma once
inline void (*hostWorker)(void*) = nullptr;
inline int xTaskCreate(void (*fn)(void*), const char*,unsigned,void*,unsigned,void*) { hostWorker=fn;return 1; }
