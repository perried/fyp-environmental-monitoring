#pragma once
#include <cstddef>
#include <vector>
#include <cstring>
#include <string>
#include <map>
inline std::vector<unsigned char> legacyBlob;
inline bool preferencesOkay=true;
inline bool preferencesWriteOkay=true;
inline unsigned preferencesWrites=0;
inline std::map<std::string,std::vector<unsigned char>> preferenceStore;
class Preferences {
 std::string space;
 bool opened=false;
public:
 bool begin(const char* name, bool) { space=name;opened=preferencesOkay;return opened; }
 size_t getBytesLength(const char* key) {
  if(!opened)return 0;
  if(space=="cems-alerts"&&std::string(key)=="journal")return legacyBlob.size();
  return preferenceStore[space+"/"+key].size();
 }
 size_t getBytes(const char* key, void* target, size_t size) {
  if(!opened)return 0;
  const auto& bytes=space=="cems-alerts"&&std::string(key)=="journal"?legacyBlob:preferenceStore[space+"/"+key];
  if(size>bytes.size())return 0;memcpy(target,bytes.data(),size);return size;
 }
 size_t putBytes(const char* key,const void* data,size_t size) {
  if(!opened||!preferencesWriteOkay)return 0;
  const auto* bytes=static_cast<const unsigned char*>(data);
  preferenceStore[space+"/"+key]={bytes,bytes+size};++preferencesWrites;return size;
 }
 void end() { opened=false; }
};
