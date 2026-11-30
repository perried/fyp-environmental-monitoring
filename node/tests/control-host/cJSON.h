#pragma once
// Typed document fixture: test production validation/control logic without
// replacing or reimplementing the external cJSON parser.
#include <map>
#include <string>
struct cJSON {
 int type=0;
 double valuedouble=0;
 const char* valuestring=nullptr;
 std::map<std::string,cJSON> fields;
};
inline cJSON testDocument;
inline cJSON jsonNumber(double value) { cJSON item;item.type=2;item.valuedouble=value;return item; }
inline cJSON jsonString(const char* value) { cJSON item;item.type=1;item.valuestring=value;return item; }
inline cJSON* cJSON_Parse(const char*) { return new cJSON(testDocument); }
inline const cJSON* cJSON_GetObjectItemCaseSensitive(const cJSON* root,const char* key) {
 if(!root)return nullptr;auto found=root->fields.find(key);return found==root->fields.end()?nullptr:&found->second;
}
inline bool cJSON_IsString(const cJSON* item) { return item&&item->type==1&&item->valuestring; }
inline bool cJSON_IsNumber(const cJSON* item) { return item&&item->type==2; }
inline void cJSON_Delete(cJSON* root) { delete root; }
