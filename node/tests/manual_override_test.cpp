#ifdef NDEBUG
#undef NDEBUG
#endif
#include <cassert>
#include <cstring>
#include <iostream>
#include "../EnvironmentalMonitor/RemoteActuators.cpp"
void command(unsigned index,const char* mode,unsigned revision,int64_t expires) {
 testDocument.fields={{"node_id",jsonString("NODE001")},{"schema_version",jsonNumber(1)},
  {"actuator",jsonString(index?"buzzer":"fan")},{"mode",jsonString(mode)},
  {"revision",jsonNumber(revision)},{"expires_at",jsonNumber(expires)}};
 RemoteActuators::receive(index,"fixture",7);RemoteActuators::poll();
}
int main() {
 preferenceStore.clear();RemoteActuators::begin();const int64_t now=time(nullptr);
 testMillis=1000;command(0,"OFF",1,now+300);command(1,"OFF",1,now+300);
 RemoteActuators::update(true,true,false,now);
 assert(!RemoteActuators::fanOn()&&!RemoteActuators::buzzerOn());
 assert(strstr(RemoteActuators::acknowledgment(1),"smoke_silenced"));
 const auto writes=preferencesWrites;testMillis=2000;command(0,"OFF",1,now+300);assert(preferencesWrites==writes);
 testMillis=300999;RemoteActuators::update(true,true,false,now);assert(!RemoteActuators::fanOn());
 testMillis=301000;RemoteActuators::update(true,true,false,now);assert(RemoteActuators::fanOn()&&RemoteActuators::buzzerOn());
 command(0,"OFF",2,now+300);RemoteActuators::update(true,false,true,now);assert(!RemoteActuators::fanOn());
 RemoteActuators::update(true,false,true,now+301);assert(RemoteActuators::fanOn());
 command(0,"ON",3,now+300);RemoteActuators::update(false,false,false,now);assert(RemoteActuators::fanOn());
 assert(RemoteActuators::resetBuzzerToAutomatic());RemoteActuators::update(false,false,false,now);assert(!RemoteActuators::buzzerOn());
 command(1,"ON",2,now+300);assert(RemoteActuators::buzzerOn()==false);RemoteActuators::update(false,false,false,now);assert(RemoteActuators::buzzerOn());
 preferencesWriteOkay=false;assert(!RemoteActuators::resetBuzzerToAutomatic());preferencesWriteOkay=true;
 command(0,"OFF",4,now+300);for(auto& control:controls)control=Control();RemoteActuators::begin();
 RemoteActuators::update(true,false,false,now+301);assert(RemoteActuators::fanOn());
 std::cout<<"PASS manual overrides: active-alarm OFF, 300-second expiry, replay, fault/manual ON and reset cancellation\n";
}
