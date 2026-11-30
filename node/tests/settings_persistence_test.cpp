#ifdef NDEBUG
#undef NDEBUG
#endif
#include <cassert>
#include <cstring>
#include <iostream>
#include "../EnvironmentalMonitor/RemoteSettings.cpp"
namespace NodeAlerts { void configurationChanged() {} }
void command(unsigned revision,double temperature) {
 testDocument.fields={{"node_id",jsonString("NODE001")},{"schema_version",jsonNumber(1)},
  {"revision",jsonNumber(revision)},{"temperature",jsonNumber(temperature)},
  {"humidity_low",jsonNumber(40)},{"humidity_high",jsonNumber(55)}};
 RemoteSettings::receive("fixture",7);RemoteSettings::poll();
}
int main() {
 preferenceStore.clear();RemoteSettings::begin();command(1,29.5);
 assert(RemoteSettings::temperature()==29.5f);assert(strstr(RemoteSettings::acknowledgment(),"applied"));
 const auto writes=preferencesWrites;command(1,29.5);assert(preferencesWrites==writes);
 current=Settings{magic,0,27,40,55};RemoteSettings::begin();assert(RemoteSettings::temperature()==29.5f);
 command(1,31);assert(strstr(RemoteSettings::acknowledgment(),"revision_conflict"));
 preferencesWriteOkay=false;command(2,31);assert(RemoteSettings::temperature()==29.5f);
 assert(strstr(RemoteSettings::acknowledgment(),"storage_failed"));preferencesWriteOkay=true;
 command(2,31);assert(RemoteSettings::temperature()==31);
 std::cout<<"PASS settings: NVS reboot persistence, idempotent replay, conflict and failed-write preservation\n";
}
