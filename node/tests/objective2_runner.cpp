#ifdef NDEBUG
#undef NDEBUG
#endif
// Executes the actual production NodeAlerts and AlertJournal, replacing hardware APIs only.
#include <cassert>
#include <iostream>
#include "../EnvironmentalMonitor/NodeAlerts.cpp"
namespace RemoteSettings {
float temperature(){return 27;} float humidityLow(){return 40;} float humidityHigh(){return 55;}
}
static int tests=0;
void fresh() { legacyBlob.clear();preferenceStore.clear();preferencesWriteOkay=true;preferencesOkay=true;files.clear(); mountOkay=true;failRename=false;failRemove=false;writeBudget=-1;NodeAlerts::begin(); }
void ack() { const char* p=NodeAlerts::pending();assert(p);std::string id=waitingId;NodeAlerts::accepted(id.c_str());NodeAlerts::poll(); }
int main() {
 const int64_t at=1795000000000000LL;
 // Classification is independent of durable delivery priority and local heat state.
 fresh();NodeAlerts::power(true,at);assert(strstr(NodeAlerts::pending(),"\"severity\":\"CRITICAL\""));assert(journal.queue[waitingIndex].priority==1);++tests;
 fresh();NodeAlerts::gas(false,true,at);assert(journal.count==0);NodeAlerts::gas(true,true,at);
 assert(strstr(NodeAlerts::pending(),"\"severity\":\"CRITICAL\""));assert(journal.queue[waitingIndex].priority==1);++tests;
 fresh();NodeAlerts::temperatures(false,true,at,true);assert(!NodeAlerts::temperatureActive());
 assert(strstr(NodeAlerts::pending(),"\"severity\":\"WARNING\""));ack();
 NodeAlerts::begin();assert(!NodeAlerts::temperatureActive());
 NodeAlerts::temperatures(true,true,at+1);assert(NodeAlerts::temperatureActive());
 assert(strstr(NodeAlerts::pending(),"resolution"));ack();assert(strstr(NodeAlerts::pending(),"\"severity\":\"CRITICAL\""));
 assert(journal.queue[waitingIndex].priority==2);ack();NodeAlerts::temperatures(false,true,at+2,true);
 assert(journal.count==0);NodeAlerts::temperatures(false,true,at+3);assert(journal.count==1);ack();++tests;
 fresh();testMillis=0;NodeAlerts::humidity(70,at);testMillis=60000;NodeAlerts::humidity(70,at+60000000);
 assert(strstr(NodeAlerts::pending(),"\"severity\":\"WARNING\""));assert(journal.queue[waitingIndex].priority==2);++tests;

 fresh(); NodeAlerts::simulate(2,at); NodeAlerts::simulate(3,at+1); NodeAlerts::simulate(0,at+2); NodeAlerts::simulate(1,at+3);
 assert(journal.count==4); assert(journal.queue[AlertJournal::select(journal.queue,journal.count)].priority==1);
 unsigned order[]={1,1,2,3};
 for(unsigned i=0;i<4;++i) {
  const char* p=NodeAlerts::pending();assert(p);assert(journal.queue[waitingIndex].priority==order[i]);
  std::cout << "WIRE " << p << "\n";
  // Lost/foreign acknowledgement must keep the event. Reboot with pending payload intact.
  std::string original=p, id=waitingId;NodeAlerts::accepted("wrong-id");NodeAlerts::poll();assert(journal.count==4-i);
  NodeAlerts::begin();assert(journal.count==4-i);assert(original==NodeAlerts::pending());ack();
 }
 ++tests;
 // A real hazard detected before NTP is durable and resolves safely after UTC appears.
 fresh();NodeAlerts::power(true,0);assert(journal.count==1);assert(strstr(NodeAlerts::pending(),"unknown"));
 NodeAlerts::begin();assert(journal.active[2].level==2);NodeAlerts::power(false,at);assert(journal.count==2);ack();ack();++tests;
 // A cooling Warning persists the safety latch and remains priority 2 across reboot.
 fresh();NodeAlerts::temperatures(true,true,at);ack();
 NodeAlerts::temperatures(true,true,at+1,false,true);assert(journal.active[0].level==3);
 assert(strstr(NodeAlerts::pending(),"resolution"));ack();
 assert(strstr(NodeAlerts::pending(),"\"severity\":\"WARNING\""));assert(journal.queue[waitingIndex].priority==2);ack();
 NodeAlerts::begin();assert(NodeAlerts::temperatureActive());
 NodeAlerts::temperatures(true,true,at+2);assert(journal.active[0].level==2);ack();
 assert(strstr(NodeAlerts::pending(),"\"severity\":\"CRITICAL\""));ack();
 NodeAlerts::temperatures(true,true,at+3,false,true);ack();ack();
 NodeAlerts::temperatures(false,true,at+4);ack();assert(!NodeAlerts::temperatureActive());++tests;
 // Reserve 16 slots for emergencies, never evict old events on capacity exhaustion.
 fresh();for(unsigned i=0;i<8;++i)NodeAlerts::simulate(3,at+i);
 NodeAlerts::simulate(3,at);assert(journal.count==8);
 for(unsigned i=0;i<8;++i)NodeAlerts::simulate(2,at+i);assert(journal.count==16);
 for(unsigned i=0;i<16;++i)NodeAlerts::simulate(0,at+i);
 assert(journal.count==32);std::string first=NodeAlerts::pending();NodeAlerts::simulate(1,at);assert(journal.count==32);assert(first==NodeAlerts::pending());
 NodeAlerts::begin();assert(journal.count==32);++tests;
 // Every possible short-write boundary leaves the prior committed emergency recoverable.
 for(int cut=0;cut<static_cast<int>(sizeof(AlertJournal::Header)+offsetof(Journal,queue)+2*sizeof(Event));++cut) {
  fresh();NodeAlerts::simulate(0,at);auto before=files;std::string original=NodeAlerts::pending();
  writeBudget=cut;NodeAlerts::simulate(1,at+1);writeBudget=-1;NodeAlerts::begin();
  assert(journal.count>=1);assert(original==NodeAlerts::pending());
 }
 ++tests;
 fresh();NodeAlerts::simulate(0,at);failRename=true;NodeAlerts::simulate(1,at);failRename=false;NodeAlerts::begin();assert(journal.count==1);++tests;
 fresh();NodeAlerts::simulate(0,at);NodeAlerts::simulate(1,at);failRemove=true;NodeAlerts::simulate(2,at);failRemove=false;NodeAlerts::begin();assert(journal.count==2);++tests;
 // Corrupt newest bank: recover the prior verified bank; both corrupt -> fail closed.
 fresh();NodeAlerts::simulate(0,at);auto committed=files;NodeAlerts::simulate(1,at);
 auto& newest=files["/alerts0.bin"];assert(!newest.empty());newest.back()^=1;NodeAlerts::begin();assert(available&&journal.count==1);
 files["/alerts1.bin"].back()^=1;NodeAlerts::begin();assert(!available);++tests;
 fresh();NodeAlerts::simulate(0,at);mountOkay=false;NodeAlerts::begin();assert(!available);mountOkay=true;NodeAlerts::begin();assert(journal.count==1);++tests;
 // Failed ACK checkpoint retains the event. Lost ACK/reboot replays the immutable ID.
 fresh();NodeAlerts::simulate(0,at);NodeAlerts::pending();NodeAlerts::accepted(waitingId);writeBudget=4;NodeAlerts::poll();assert(journal.count==1);writeBudget=-1;NodeAlerts::poll();assert(journal.count==0);NodeAlerts::begin();assert(journal.count==0);++tests;
 // Same-priority real open/close order and unchanged transitions do not write flash.
 fresh();NodeAlerts::gas(true,true,at);auto bytes=files;NodeAlerts::gas(true,true,at);assert(files==bytes);NodeAlerts::gas(true,false,at+1);assert(journal.count==1&&NodeAlerts::smokeActive());std::string smokeId=NodeAlerts::smokeAlertId();assert(NodeAlerts::resetSmoke(smokeId.c_str(),true,at+1)==nullptr);assert(journal.count==2);assert(strstr(NodeAlerts::pending(),"message_type\":\"alert"));ack();assert(strstr(NodeAlerts::pending(),"resolution"));++tests;
 // Confirmed smoke latches through clean/invalid samples and reboot; only an explicit safe reset clears it.
 fresh();NodeAlerts::gas(true,true,at);std::string latchedId=NodeAlerts::smokeAlertId();ack();
 NodeAlerts::gas(true,false,at+1);NodeAlerts::gas(false,false,at+2);assert(NodeAlerts::smokeActive()&&journal.count==0);
 NodeAlerts::begin();assert(NodeAlerts::smokeActive());
 assert(strcmp(NodeAlerts::resetSmoke(latchedId.c_str(),false,at+3),"smoke_not_clear")==0);
 assert(strcmp(NodeAlerts::resetSmoke("wrong",true,at+3),"alert_not_active")==0);
 preferencesWriteOkay=false;assert(NodeAlerts::resetSmoke(latchedId.c_str(),true,at+4));assert(NodeAlerts::smokeActive());preferencesWriteOkay=true;
 assert(!NodeAlerts::resetSmoke(latchedId.c_str(),true,at+5));assert(!NodeAlerts::smokeActive());
 assert(strstr(NodeAlerts::pending(),"manual_reset\":true"));ack();NodeAlerts::begin();assert(!NodeAlerts::smokeActive());
 NodeAlerts::gas(true,true,at+6);assert(NodeAlerts::smokeActive());std::string newer=NodeAlerts::smokeAlertId();
 assert(!NodeAlerts::resetSmoke(latchedId.c_str(),true,at+7));assert(NodeAlerts::smokeActive()&&newer==NodeAlerts::smokeAlertId());++tests;
 // Historical already-cleared device episodes can be confirmed safe without resurrecting an old close ID.
 fresh();assert(!NodeAlerts::resetSmoke("legacy-orphan",true,at));assert(!NodeAlerts::smokeActive()&&journal.count==0);
 NodeAlerts::begin();assert(NodeAlerts::smokeResetApplied("legacy-orphan"));++tests;
 // A full delivery queue cannot silence a detected hazard; the independent NVS latch survives reboot.
 fresh();for(unsigned i=0;i<32;++i)NodeAlerts::simulate(0,at+i);
 NodeAlerts::gas(true,true,at+40);assert(NodeAlerts::smokeActive()&&journal.active[1].level==0);
 NodeAlerts::begin();assert(NodeAlerts::smokeActive());ack();NodeAlerts::gas(false,false,at+41);
 assert(journal.active[1].level==2);++tests;
 // A newly arriving emergency preempts a lower retry; stale receipts cannot remove it.
 fresh();NodeAlerts::simulate(2,at);NodeAlerts::pending();std::string lowId=waitingId;
 NodeAlerts::simulate(0,at);NodeAlerts::pending();assert(lowId!=waitingId);assert(!NodeAlerts::accepted(lowId.c_str()));NodeAlerts::poll();assert(journal.count==2);ack();NodeAlerts::pending();assert(lowId==waitingId);ack();++tests;
 // Counters count observed real transitions once across failed writes/retries.
 fresh();writeBudget=4;NodeAlerts::power(true,0);assert(generated==1&&stored==0&&rejected==1);
 NodeAlerts::power(true,0);assert(generated==1&&stored==0);writeBudget=-1;NodeAlerts::power(true,0);assert(generated==1&&stored==1);
 NodeAlerts::power(false,at);assert(generated==2&&stored==2);ack();ack();assert(acknowledgedEvents==2);++tests;
 // Import all deployed NVS layouts without altering their immutable payloads or blobs.
 for(unsigned version=1;version<=3;++version) {
  fresh();files.clear();LegacyEvent event={};strcpy(event.id,"legacy-open");strcpy(event.payload,"{\"message_id\":\"legacy-open\",\"alert_type\":\"POWER_LOSS\",\"priority\":2}");
  auto import=[&](auto& old) {
   old.version=version;old.count=1;old.queue[0]=event;
   auto p=reinterpret_cast<const unsigned char*>(&old);legacyBlob.assign(p,p+sizeof(old));
   auto before=legacyBlob;NodeAlerts::begin();assert(available&&journal.count==1&&journal.queue[0].priority==1);
   assert(strcmp(NodeAlerts::pending(),event.payload)==0);assert(legacyBlob==before);ack();NodeAlerts::begin();assert(journal.count==0);assert(legacyBlob==before);
  };
  if(version==1){LegacyJournal old={};import(old);}else if(version==2){LegacyJournalV2 old={};import(old);}else{LegacyJournalV3 old={};import(old);}
 }
 ++tests;
 fresh();files.clear();legacyBlob={1,2,3};NodeAlerts::begin();assert(!available&&files.empty());legacyBlob.clear();preferencesOkay=false;NodeAlerts::begin();assert(!available&&files.empty());++tests;
 std::cout << "CUT_POINTS " << (sizeof(AlertJournal::Header)+offsetof(Journal,queue)+2*sizeof(Event)) << "\n";
 std::cout << "PASS " << tests << " production firmware scenario groups\n";
}

