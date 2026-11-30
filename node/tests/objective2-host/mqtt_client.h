#pragma once
#include <vector>
#include <string>
using esp_mqtt_client_handle_t = void*;
inline std::vector<std::string> published;
inline int esp_mqtt_client_publish(void*,const char*,const char* data,int length,int qos,int retain) {
 if(qos!=0||retain!=0)__builtin_trap();published.emplace_back(data,length);return 0;
}
