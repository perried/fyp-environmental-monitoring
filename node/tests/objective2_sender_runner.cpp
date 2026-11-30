#ifdef NDEBUG
#undef NDEBUG
#endif
#include <cassert>
#include <iostream>
#include "../EnvironmentalMonitor/MessageSender.cpp"
void drain() { if(setjmp(endWorker)==0)hostWorker(nullptr); }
int main() {

 assert(MessageSender::begin(reinterpret_cast<void*>(1)));MessageSender::connection(true);
 assert(MessageSender::queue("topic","routineA",8));assert(MessageSender::queue("topic","routineB",8));
 assert(MessageSender::queue("topic","emergency",9,true));assert(published.empty());drain();
 assert((published==std::vector<std::string>{"emergency","routineA","routineB"}));
 published.clear();assert(MessageSender::queue("topic","old",3));MessageSender::connection(false);
 assert(!MessageSender::queue("topic","offline",7));MessageSender::connection(true);
 assert(MessageSender::queue("topic","new",3,true));drain();assert((published==std::vector<std::string>{"new"}));
 published.clear();for(int i=0;i<8;++i)assert(MessageSender::queue("topic","sample",6));assert(!MessageSender::queue("topic","full",4));
 assert(MessageSender::queue("topic","warning",7,true));assert(MessageSender::queue("topic","fire",4,true));drain();assert(published.size()==9&&published[0]=="fire");
 assert(!MessageSender::queue("topic","bad",1024));assert(!MessageSender::queue("topic",nullptr,0));
 std::cout << "PASS 4 production sender scenario groups: nonblocking mailbox, priority, stale-connection discard, bounded capacity\n";
}
