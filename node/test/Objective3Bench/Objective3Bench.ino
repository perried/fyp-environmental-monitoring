// Isolated Objective 3 experiment. No LittleFS or production-topic writes.
// Wi-Fi SDK radio calibration may update NVS despite RAM-only Wi-Fi settings.
// Production monitoring is suspended while this temporary sketch is installed.
#include <Arduino.h>
#include <WiFi.h>
#include "../../EnvironmentalMonitor/Secrets.h"
#include "Objective3Aggregator.h"

using namespace cems_p3;
static const char* identity = "NODE001_P3_BENCH";
static const uint32_t durationMs = 600000; // ten real minutes, not a virtual hour
WiFiClient links[3];
Aggregator aggregation;
bool running=false, flat=false, invalid=false;
uint32_t began=0, nextSample=0, lastIo[3]={};
uint32_t sent[3]={}, failed[3]={}, payloadBytes[3]={}, socketBytes[3]={};

bool sendPacket(int mode, const uint8_t* data, size_t size) {
  size_t n=links[mode].write(data,size);
  socketBytes[mode]+=n;
  lastIo[mode]=millis();
  if(n!=size) invalid=true;
  return n==size;
}
bool connectMode(int mode) {
  links[mode].stop();
  if(!links[mode].connect(Secrets::mqttHost,Secrets::mqttPort,1500)) return false;
  links[mode].setTimeout(1500);
  char id[64]; snprintf(id,sizeof id,"%s_%s",identity,modeName((Mode)mode));
  uint8_t packet[100]={0x10,0,0,4,'M','Q','T','T',4,2,0,60,0,0};
  size_t len=strlen(id); packet[1]=12+len; packet[13]=len;
  memcpy(packet+14,id,len);
  if(!sendPacket(mode,packet,14+len)) return false;
  uint8_t response[4];
  if(links[mode].readBytes(response,4)!=4 || response[0]!=0x20 || response[3]!=0) return false;
  return true;
}
void output(const Emission& e,void*) {
  int m=int(e.mode); char body[300],topic[100];
  size_t length=encodeJson(e,identity,body,sizeof body);
  snprintf(topic,sizeof topic,"fyp/objective3/%s/%s",identity,modeName(e.mode));
  size_t topicLength=strlen(topic), remaining=2+topicLength+length;
  uint8_t packet[420]; size_t pos=0; packet[pos++]=0x30;
  do { uint8_t digit=remaining%128; remaining/=128; packet[pos++]=digit|(remaining?128:0); } while(remaining);
  packet[pos++]=topicLength>>8; packet[pos++]=topicLength&255;
  memcpy(packet+pos,topic,topicLength);pos+=topicLength;
  memcpy(packet+pos,body,length);pos+=length;
  bool ok=length && links[m].connected() && sendPacket(m,packet,pos);
  if(ok){++sent[m];payloadBytes[m]+=length;}else{++failed[m];invalid=true;}
}
void startTrial(bool control) {
  if(running) return;
  flat=control; invalid=false;
  aggregation=Aggregator();
  memset(sent,0,sizeof sent);memset(failed,0,sizeof failed);
  memset(payloadBytes,0,sizeof payloadBytes);memset(socketBytes,0,sizeof socketBytes);
  for(int i=0;i<3;++i) if(!connectMode(i)){Serial.println("P3,CONNECT_FAILED");return;}
  began=millis();nextSample=0;running=true;
  Serial.printf("P3,START,%s,duration_ms=%lu,real_time=1,injected=1\n",flat?"flat":"ramp",(unsigned long)durationMs);
}
void setup() {
  // Existing active-HIGH fan/buzzer remain off; no simulated actuator commands.
  pinMode(32,OUTPUT);digitalWrite(32,LOW);pinMode(33,OUTPUT);digitalWrite(33,LOW);
  Serial.begin(115200);
  WiFi.persistent(false);WiFi.mode(WIFI_STA);WiFi.setSleep(false);
  WiFi.begin(Secrets::wifiSsid,Secrets::wifiPassword);
  Serial.println("P3,BENCH,NOT_PRODUCTION; r=ramp f=flat; each 600 real seconds");
}
void loop() {
  if(Serial.available()){char command=Serial.read();if(command=='r'||command=='f')startTrial(command=='f');}
  if(!running){delay(5);return;}
  for(int i=0;i<3;++i){
    while(links[i].available()) links[i].read();
    if(!links[i].connected())invalid=true;
    if(uint32_t(millis()-lastIo[i])>=20000){const uint8_t ping[]={0xc0,0};sendPacket(i,ping,2);}
  }
  uint32_t elapsed=millis()-began;
  if(elapsed<nextSample){delay(1);return;}
  if(elapsed-nextSample>250)invalid=true;
  if(nextSample>=durationMs){
    aggregation.advance(durationMs,output,nullptr);running=false;
    for(int i=0;i<3;++i){
      const uint8_t disconnect[]={0xe0,0};sendPacket(i,disconnect,2);links[i].stop();
      Serial.printf("P3,SUMMARY,%s,%lu,%lu,%lu,%lu\n",modeName((Mode)i),(unsigned long)sent[i],(unsigned long)payloadBytes[i],(unsigned long)socketBytes[i],(unsigned long)failed[i]);
    }
    Serial.printf("P3,END,%s,valid=%d,wall_ms=%lu\n",flat?"flat":"ramp",!invalid,(unsigned long)elapsed);
    return;
  }
  float t=25.f+(flat?0.f:2.f*float(nextSample)/3600000.f);
  aggregation.onSample(nextSample,t,52.f,output,nullptr);nextSample+=5000;
}
