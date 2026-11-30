#include "../test/Objective3Bench/Objective3Aggregator.h"
#include <assert.h>
#include <stdlib.h>
#include <stdio.h>
#include <string.h>
#include <math.h>
using namespace cems_p3;

struct Row { double timeHr, tempC; };
struct Trial {
  int count[3]; size_t payload[3], mqtt[3];
  Row rows[3][750];
  Trial() { memset(count, 0, sizeof(count)); memset(payload, 0, sizeof(payload));
            memset(mqtt, 0, sizeof(mqtt)); }
};
static const char* kNode = "NODE001_P3_BENCH";
static FILE* captureOut = NULL;
static FILE* allCapture = NULL;
static const char* currentScenario = "";
static int currentTrial = 0;
static const char* topic(Mode m) {
  switch (m) {
    case RAW: return "fyp/objective3/NODE001_P3_BENCH/raw";
    case AGG60: return "fyp/objective3/NODE001_P3_BENCH/agg60";
    default: return "fyp/objective3/NODE001_P3_BENCH/agg300";
  }
}
static void sink(const Emission& e, void* arg) {
  Trial& out = *static_cast<Trial*>(arg);
  int i = (int)e.mode;
  char payload[256];
  size_t len = encodeJson(e, kNode, payload, sizeof payload);
  assert(len > 0);
  // Test JSON is valid by inspecting encoded shape and lengths.
  assert(payload[0] == '{' && payload[len-1] == '}');
  if (allCapture != NULL) fprintf(allCapture, "%s %d %s %s\n", currentScenario, currentTrial, topic(e.mode), payload);
  if (captureOut != NULL) fprintf(captureOut, "%s %s\n", topic(e.mode), payload);
  out.payload[i] += len;
  out.mqtt[i] += mqttQoS0Bytes(strlen(topic(e.mode)), len);
  assert(out.count[i] < 750);
  // Use centre time of window as the representative time for AVG.
  double centreMs = (e.mode == RAW) ? e.startMs :
        (double(e.startMs) + double(e.endMs)) / 2.;
  out.rows[i][out.count[i]++] = {centreMs / 3600000.0, e.tempAvg};
  if (e.mode == AGG60) assert(e.samples == 12);
  if (e.mode == AGG300) assert(e.samples == 60);
}
static double regressionSlope(const Row* r, int n) {
  double sx=0,sy=0,sxx=0,sxy=0;
  for(int i=0;i<n;i++) {sx+=r[i].timeHr; sy+=r[i].tempC;
                       sxx+=r[i].timeHr*r[i].timeHr; sxy+=r[i].timeHr*r[i].tempC;}
  double den=n*sxx-sx*sx;
  assert(fabs(den)>1e-12);
  return (n*sxy-sx*sy)/den;
}
static uint32_t rngState=1234567;
static double noise(double maxAbs){
  rngState=rngState*1664525u+1013904223u;
  return (double((rngState>>8)&0xffffff)/16777215.0*2.0 -1.0)*maxAbs;
}
static void run(const char* scenario, int trialId, double slope, double noiseAmplitude,
                bool printSummary) {
  currentScenario=scenario; currentTrial=trialId;
  Aggregator a;
  Trial output;
  rngState=1234567u + uint32_t(trialId)*97u;
  for(int i=0;i<720;i++) {
    double timeHr = double(i*5000)/3600000.0;
    double temperature = 25.0 + slope*timeHr + noise(noiseAmplitude);
    a.onSample(uint32_t(i*5000), float(temperature), 52.f, sink, &output);
  }
  a.advance(3600000UL, sink, &output);
  assert(output.count[RAW] == 720 && output.count[AGG60] == 60 && output.count[AGG300] == 12);
  if (printSummary) {
    for(int i=0;i<3;i++) {
      double actualSlope=regressionSlope(output.rows[i],output.count[i]);
      printf("%s,%d,%s,%d,%zu,%zu,%.6f,%.4f,%.4f\n",
        scenario, trialId, modeName((Mode)i), output.count[i],
        output.payload[i], output.mqtt[i],actualSlope,
        double(output.payload[i])/60.0,
        double(output.mqtt[i])/60.0);
    }
  }
  for(int i=0;i<3;i++) {
    double s=regressionSlope(output.rows[i],output.count[i]);
    if (slope==2.) assert(s>1.5 && fabs(s-2.) < 0.08);
    else assert(fabs(s)<0.3);
  }
}
int main(int argc,char**argv){
  if (argc == 2 && (!strcmp(argv[1], "--capture-ramp") || !strcmp(argv[1], "--capture-flat"))) {
    captureOut = stdout;
    run(!strcmp(argv[1], "--capture-ramp") ? "ramp" : "flat", 0,
        !strcmp(argv[1], "--capture-ramp") ? 2.0 : 0.0, 0.12, false);
    return 0;
  }
  allCapture = fopen("extended-wire.log", "w"); assert(allCapture != NULL);
  printf("scenario,trial,mode,messages,payload_bytes,mqtt_frame_bytes,slope_C_per_hr,payload_B_per_min,mqtt_B_per_min\n");
  // 100 seeded positive trials and 100 negative controls, common sample stream each.
  for (int i=0;i<100;i++) run("ramp",i,2.,0.12,true);
  for (int i=0;i<100;i++) run("flat",i,0.,0.12,true);
  fprintf(stderr,"PASS: 200 simulated trials x 3 modes; 1h each; bounds, counts, slope controls.\n");
  return 0;
}
