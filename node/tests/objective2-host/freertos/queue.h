#pragma once
#include <deque>
#include <vector>
#include <cstring>
#include <csetjmp>
inline jmp_buf endWorker;
struct HostQueue { unsigned capacity, size; std::deque<std::vector<uint8_t>> entries; };
using QueueHandle_t = HostQueue*;
inline QueueHandle_t xQueueCreate(unsigned n,unsigned size) { return new HostQueue{n,size,{}}; }
inline void vQueueDelete(QueueHandle_t q) { delete q; }
inline int xQueueSend(QueueHandle_t q,const void* data,unsigned ticks) {
 if(ticks)__builtin_trap();if(q->entries.size()==q->capacity)return 0;
 auto p=static_cast<const uint8_t*>(data);q->entries.emplace_back(p,p+q->size);return 1;
}
inline int xQueueOverwrite(QueueHandle_t q,const void* data) {
 if(q->capacity!=1)__builtin_trap();q->entries.clear();return xQueueSend(q,data,0);
}
inline int xQueueReceive(QueueHandle_t q,void* data,unsigned ticks) {
 if(q->entries.empty()) { if(ticks)longjmp(endWorker,1);return 0; }
 memcpy(data,q->entries.front().data(),q->size);q->entries.pop_front();return 1;
}
