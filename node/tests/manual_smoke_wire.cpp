#ifdef NDEBUG
#undef NDEBUG
#endif
#include <cassert>
#include <iostream>
#include <string>
#include "../EnvironmentalMonitor/NodeAlerts.cpp"
namespace RemoteSettings { float temperature(){return 28.5;} float humidityLow(){return 40;} float humidityHigh(){return 55;} }
int main() {
 NodeAlerts::begin();const int64_t now=std::time(nullptr)*1000000LL;
 NodeAlerts::gas(true,true,now-60000000);std::string id=NodeAlerts::smokeAlertId();
 std::cout<<"OPEN "<<NodeAlerts::pending()<<"\n";
 NodeAlerts::accepted(waitingId);NodeAlerts::poll();
 NodeAlerts::gas(true,false,now);assert(NodeAlerts::smokeActive()&&!NodeAlerts::queued());
 assert(!NodeAlerts::resetSmoke(id.c_str(),true,now));assert(!NodeAlerts::smokeActive());
 std::cout<<"CLOSE "<<NodeAlerts::pending()<<"\n";
}
