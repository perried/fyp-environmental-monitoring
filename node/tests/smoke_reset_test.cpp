#ifdef NDEBUG
#undef NDEBUG
#endif
#include <cassert>
#include <cstring>
#include <string>
#include <iostream>
#include "../EnvironmentalMonitor/SmokeReset.cpp"
bool testSmoke=true,testValid=true,testLatch=true,testBuzzerStorage=true;
std::string testId="smoke-1",testResetId;
unsigned testClears=0,testAuto=0;
int64_t testClock=time(nullptr);
namespace Telemetry { int64_t utcSeconds() {return testClock;} }
namespace Mq2 { bool confirmedClear() {return testValid&&!testSmoke;} bool reading(bool& detected) {detected=testSmoke;return testValid;} }
namespace RemoteActuators { bool resetBuzzerToAutomatic() {++testAuto;return testBuzzerStorage;} }
namespace NodeAlerts {
bool smokeActive() {return testLatch;}
const char* smokeAlertId() {return testLatch?testId.c_str():nullptr;}
bool smokeResetApplied(const char* id) {return testResetId==id;}
const char* resetSmoke(const char* id,bool clear,int64_t) {
 if(!clear)return "smoke_not_clear";assert(!testLatch||testId==id);testResetId=id;testLatch=false;++testClears;return nullptr;
}
}
void command(unsigned revision,const char* id,int64_t expires) {
 testDocument.fields={{"node_id",jsonString("NODE001")},{"schema_version",jsonNumber(1)},
  {"revision",jsonNumber(revision)},{"alert_id",jsonString(id)},{"expires_at",jsonNumber(expires)}};
 SmokeReset::receive("fixture",7);SmokeReset::poll();
}
int main() {
 preferenceStore.clear();SmokeReset::begin();const int64_t now=time(nullptr);
 command(1,"smoke-1",now+300);assert(testLatch&&strstr(SmokeReset::acknowledgment(),"smoke_not_clear"));
 testSmoke=false;command(1,"smoke-1",now+300);assert(testLatch&&testClears==0); // No delayed automatic reset.
 command(2,"smoke-1",now+300);assert(!testLatch&&testClears==1&&testAuto==1);assert(strstr(SmokeReset::acknowledgment(),"applied"));
 SmokeReset::begin();testLatch=true;testId="smoke-2";command(2,"smoke-1",now+300);assert(testLatch&&testClears==1&&testAuto==1);
 testValid=false;command(3,"smoke-2",now+300);assert(testLatch&&strstr(SmokeReset::acknowledgment(),"smoke_not_clear"));
 testValid=true;command(4,"smoke-2",now-1);assert(testLatch&&strstr(SmokeReset::acknowledgment(),"reset_expired"));
 testBuzzerStorage=false;command(5,"smoke-2",now+300);assert(testLatch&&strstr(SmokeReset::acknowledgment(),"storage_failed"));
 testBuzzerStorage=true;command(6,"wrong-id",now+300);assert(testLatch&&strstr(SmokeReset::acknowledgment(),"alert_not_active"));
 command(7,"smoke-2",now+300);assert(!testLatch&&testClears==2);
 testLatch=true;testId="smoke-3";Result interrupted;interrupted.revision=8;
 strcpy(interrupted.alertId,"smoke-3");interrupted.observed=now;interrupted.state=0;
 assert(prefs.putBytes("result",&interrupted,sizeof(interrupted))==sizeof(interrupted));
 SmokeReset::begin();command(8,"smoke-3",now+300);assert(testLatch&&strstr(SmokeReset::acknowledgment(),"reset_interrupted"));
 testClock=0;command(9,"smoke-3",now+300);assert(testLatch&&strstr(SmokeReset::acknowledgment(),"clock_unavailable"));testClock=now;
 testLatch=false;command(10,"legacy-orphan",now+300);assert(strstr(SmokeReset::acknowledgment(),"applied"));
 std::cout<<"PASS smoke reset: unsafe/warm-up rejection, no delayed clear, NVS replay, expiry, target identity and buzzer storage failure\n";
}
