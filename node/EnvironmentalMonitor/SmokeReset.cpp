#include <Arduino.h>
#include <Preferences.h>
#include <cJSON.h>
#include <cmath>
#include <cstring>
#include <time.h>
#include "Config.h"
#include "Mq2.h"
#include "NodeAlerts.h"
#include "RemoteActuators.h"
#include "SmokeReset.h"
#include "Telemetry.h"

namespace {
struct Result {
  uint32_t magic = 0x52535431, revision = 0;
  char alertId[81] = {};
  uint32_t state = 0; // 0=in progress (never retried automatically), 1=applied, 2=rejected.
  int64_t observed = 0;
  char error[40] = {};
} current;
Preferences prefs;
bool available = false;
portMUX_TYPE lock = portMUX_INITIALIZER_UNLOCKED;
char mailbox[512] = {}, ack[512] = {};
bool waiting = false;
bool persist(const Result& result) {
  return available && prefs.putBytes("result", &result, sizeof(result)) == sizeof(result);
}
void reply(const Result& result) {
  const time_t seconds = result.observed;
  tm utc; gmtime_r(&seconds, &utc);
  char at[32]; strftime(at, sizeof(at), "%Y-%m-%dT%H:%M:%SZ", &utc);
  snprintf(ack, sizeof(ack),
      "{\"schema_version\":1,\"node_id\":\"%s\",\"revision\":%lu,\"alert_id\":\"%s\","
      "\"status\":\"%s\",\"error\":\"%s\",\"event_time\":\"%s\"}",
      Config::nodeId, (unsigned long)result.revision, result.alertId,
      result.state == 1 ? "applied" : "rejected", result.error, at);
}
bool validId(const char* value) {
  const size_t length = value ? strlen(value) : 0;
  if (!length || length > 80) return false;
  for (size_t i=0; i<length; ++i) {
    const char c=value[i];
    if (!((c>='A'&&c<='Z')||(c>='a'&&c<='z')||(c>='0'&&c<='9')||c=='_'||c=='-')) return false;
  }
  return true;
}
}

namespace SmokeReset {
void begin() {
  ack[0]=0; waiting=false; current=Result();
  available=prefs.begin("cems-reset", false);
  Result saved;
  if (available && prefs.getBytesLength("result")==sizeof(saved) &&
      prefs.getBytes("result",&saved,sizeof(saved))==sizeof(saved) &&
      saved.magic==0x52535431 && saved.revision<=2147483647 && saved.state<=2 &&
      memchr(saved.alertId,0,sizeof(saved.alertId)) && memchr(saved.error,0,sizeof(saved.error))) {
    current=saved;
    if (current.revision && current.state==0) {
      current.state=NodeAlerts::smokeResetApplied(current.alertId)?1:2;
      if (current.state==2) strcpy(current.error,"reset_interrupted");
      persist(current);
    }
  }
}
void receive(const char* data, size_t length) {
  if (!length || length>=sizeof(mailbox)) return;
  portENTER_CRITICAL(&lock);
  memcpy(mailbox,data,length); mailbox[length]=0; waiting=true;
  portEXIT_CRITICAL(&lock);
}
void poll() {
  char input[sizeof(mailbox)];
  portENTER_CRITICAL(&lock);
  const bool ready=waiting;
  if (ready) { memcpy(input,mailbox,sizeof(input)); waiting=false; }
  portEXIT_CRITICAL(&lock);
  if (!ready) return;
  cJSON* root=cJSON_Parse(input);
  const auto* node=cJSON_GetObjectItemCaseSensitive(root,"node_id");
  const auto* version=cJSON_GetObjectItemCaseSensitive(root,"schema_version");
  const auto* revision=cJSON_GetObjectItemCaseSensitive(root,"revision");
  const auto* id=cJSON_GetObjectItemCaseSensitive(root,"alert_id");
  const auto* expires=cJSON_GetObjectItemCaseSensitive(root,"expires_at");
  if (!cJSON_IsString(node)||strcmp(node->valuestring,Config::nodeId)||
      !cJSON_IsNumber(version)||version->valuedouble!=1||!cJSON_IsNumber(revision)||
      !std::isfinite(revision->valuedouble)||revision->valuedouble<1||revision->valuedouble>2147483647||
      floor(revision->valuedouble)!=revision->valuedouble||!cJSON_IsString(id)||!validId(id->valuestring)) {
    cJSON_Delete(root); return;
  }
  Result result; result.revision=(uint32_t)revision->valuedouble;
  snprintf(result.alertId,sizeof(result.alertId),"%s",id->valuestring);
  result.observed=Telemetry::utcSeconds();
  const char* error=nullptr;
  if (result.revision<current.revision) error="stale_revision";
  else if (result.revision==current.revision) {
    if (!strcmp(result.alertId,current.alertId)) { reply(current); cJSON_Delete(root); return; }
    error="revision_conflict";
  } else {
    if (result.observed<1704067200LL) error="clock_unavailable";
    else if (!cJSON_IsNumber(expires)||!std::isfinite(expires->valuedouble)||
             floor(expires->valuedouble)!=expires->valuedouble||expires->valuedouble>result.observed+302||
             expires->valuedouble<=result.observed) error="reset_expired";
    if (!error && !persist(result)) error="storage_failed";
    if (!error && !NodeAlerts::smokeResetApplied(result.alertId)) {
      bool detected=false;
      if ((NodeAlerts::smokeAlertId()&&strcmp(result.alertId,NodeAlerts::smokeAlertId()))||(!NodeAlerts::smokeAlertId()&&NodeAlerts::smokeActive())) error="alert_not_active";
      else if (!Mq2::reading(detected)||detected||!Mq2::confirmedClear()) error="smoke_not_clear";
      else if (!RemoteActuators::resetBuzzerToAutomatic()) error="storage_failed";
      else error=NodeAlerts::resetSmoke(result.alertId,true,result.observed*1000000LL);
    }
    result.state=error?2:1;
    if (error) snprintf(result.error,sizeof(result.error),"%s",error);
    if (!persist(result)) { result.state=2; strcpy(result.error,"storage_failed"); }
    current=result;
    reply(current); cJSON_Delete(root); return;
  }
  result.state=2; snprintf(result.error,sizeof(result.error),"%s",error);
  reply(result); cJSON_Delete(root);
}
const char* acknowledgment() { return ack[0]?ack:nullptr; }
void acknowledgmentQueued() { ack[0]=0; }
}
