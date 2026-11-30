#include "../test/Objective3Bench/Objective3Aggregator.h"
#include <assert.h>
#include <vector>
#include <limits>
#include <cstring>
using namespace cems_p3;
static void collect(const Emission& e,void* p){static_cast<std::vector<Emission>*>(p)->push_back(e);}
int main(){
  std::vector<Emission> rows;
  Aggregator a;
  a.onSample(0,10,40,collect,&rows);
  a.onSample(5000,20,60,collect,&rows);
  a.onSample(10000,std::numeric_limits<float>::quiet_NaN(),50,collect,&rows);
  a.advance(60000,collect,&rows);
  assert(rows.size()==3 && rows.back().mode==AGG60 && rows.back().samples==2);
  assert(rows.back().tempMin==10 && rows.back().tempMax==20 && rows.back().tempAvg==15);
  assert(rows.back().humidityAvg==50);
  a.advance(300000,collect,&rows);
  assert(rows.size()==4 && rows.back().mode==AGG300 && rows.back().samples==2);
  a.advance(900000,collect,&rows); // Empty windows must never fabricate readings.
  assert(rows.size()==4);
  char small[8], exact[300];
  assert(encodeJson(rows.back(),"NODE001_P3_BENCH",small,sizeof small)==0);
  size_t n=encodeJson(rows.back(),"NODE001_P3_BENCH",exact,sizeof exact);
  assert(n>0 && n==strlen(exact));
  std::vector<char> truncated(n), enough(n+1);
  assert(encodeJson(rows.back(),"NODE001_P3_BENCH",truncated.data(),n)==0);
  assert(encodeJson(rows.back(),"NODE001_P3_BENCH",enough.data(),n+1)==n);
  assert(mqttQoS0Bytes(1,124)==129 && mqttQoS0Bytes(1,125)==131);
  Aggregator wrap; rows.clear(); uint32_t start=0xffff8000u;
  wrap.onSample(start,25,50,collect,&rows);
  wrap.onSample(start+5000u,27,52,collect,&rows);
  wrap.advance(start+60000u,collect,&rows);
  assert(rows.size()==3 && rows.back().samples==2 && rows.back().tempAvg==26);
  puts("PASS: finite-input exclusion, partial/empty windows, independent min/max/mean, rollover, serializer bounds and MQTT variable-length boundary");
}
