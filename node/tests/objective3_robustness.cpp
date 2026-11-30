// Supplementary deterministic stress case; incomplete windows are never primary passes.
#include "../test/Objective3Bench/Objective3Aggregator.h"
#include <assert.h>
#include <limits>
#include <cstring>
using namespace cems_p3;
static const char* scenario;
static void output(const Emission& e,void*){
  char json[300];assert(encodeJson(e,"NODE001_P3_BENCH",json,sizeof json)>0);
  printf("%s fyp/objective3/NODE001_P3_BENCH/%s %s\n",scenario,modeName(e.mode),json);
}
int main(){
  for(int positive=0;positive<2;++positive){
    scenario=positive?"ramp":"flat";Aggregator aggregation;uint32_t random=987654321;
    for(int i=0;i<720;++i){
      random=random*1664525u+1013904223u;
      float noise=(float((random>>8)&0xffffff)/16777215.f*2-1)*.5f;
      float t=25+(positive?2.f*i/720.f:0)+noise;
      if(i>=360&&i<363)t+=3; // fifteen-second door/noise transient
      if(i%37==0)t=std::numeric_limits<float>::quiet_NaN();
      aggregation.onSample(i*5000u,t,52,output,nullptr);
    }
    aggregation.advance(3600000,output,nullptr);
  }
}
