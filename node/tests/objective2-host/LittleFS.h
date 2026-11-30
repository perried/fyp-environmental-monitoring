#pragma once
#include <map>
#include <string>
#include <vector>
#include <cstring>
#include <algorithm>
inline std::map<std::string, std::vector<uint8_t>> files;
inline bool mountOkay = true, failRename = false, failRemove = false;
inline int writeBudget = -1;
class File {
 std::string path; size_t cursor=0; bool valid=false;
public:
 File()=default;
 File(const char* p, const char* mode): path(p) {
  if (*mode=='w') { files[path].clear(); valid=true; }
  else valid=files.count(path);
 }
 explicit operator bool() const { return valid; }
 size_t size() { return files[path].size(); }
 size_t read(uint8_t* target, size_t n) {
  n=std::min(n,files[path].size()-cursor); memcpy(target,files[path].data()+cursor,n);cursor+=n;return n;
 }
 size_t write(const uint8_t* data, size_t n) {
  if(writeBudget>=0) { n=std::min(n,static_cast<size_t>(writeBudget));writeBudget-=n; }
  files[path].insert(files[path].end(),data,data+n);return n;
 }
 void flush() {}
 void close() {}
};
struct MockLittleFS {
 bool begin(bool format=false) { if(format) __builtin_trap(); return mountOkay; }
 File open(const char* p, const char* mode) { return File(p,mode); }
 bool exists(const char* p) { return files.count(p); }
 bool remove(const char* p) { if(failRemove) return false;return files.erase(p); }
 bool rename(const char* from,const char* to) {
  if(failRename) return false;
  files[to]=files[from];files.erase(from);return true;
 }
};
inline MockLittleFS LittleFS;
