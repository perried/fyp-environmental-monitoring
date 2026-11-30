#pragma once
#include <LittleFS.h>
#include <stdint.h>
#include <stddef.h>
#include <string.h>

// Structured checkpoint: versioned header + active episodes + JSON event envelopes.
// CRC covers generation, size and body. Only a verified temporary file is renamed.
namespace AlertJournal {
struct Event { char id[81]; char payload[640]; uint8_t priority; uint8_t deliveryState = 1; };
inline unsigned select(const Event* events, unsigned count) {
  unsigned best = 0;
  for (unsigned i = 1; i < count; ++i)
    if (events[i].priority < events[best].priority) best = i;
  return best;
}
inline uint32_t crc(const uint8_t* bytes, size_t size, uint32_t value = 0xffffffffu) {
  while (size--) {
    value ^= *bytes++;
    for (unsigned bit = 0; bit < 8; ++bit) value = (value >> 1) ^ (0xedb88320u & (0u - (value & 1u)));
  }
  return value;
}
struct Header { uint32_t magic, generation, size, checksum; };
class Disk {
  uint32_t generation = 0;
  int bank = -1;
  static constexpr const char* paths[2] = {"/alerts0.bin", "/alerts1.bin"};
  bool verify(const char* path, Header& h, void* body, size_t capacity) {
    File file = LittleFS.open(path, "r");
    if (!file || file.read(reinterpret_cast<uint8_t*>(&h), sizeof(h)) != sizeof(h) ||
        h.magic != 0x43454d34 || h.size > capacity || file.size() != sizeof(h) + h.size) return false;
    uint32_t sum = crc(reinterpret_cast<const uint8_t*>(&h), offsetof(Header, checksum));
    uint8_t block[256]; size_t offset = 0;
    while (offset < h.size) {
      size_t n = h.size - offset; if (n > sizeof(block)) n = sizeof(block);
      if (file.read(block, n) != n) return false;
      sum = crc(block, n, sum);
      if (body) memcpy(static_cast<uint8_t*>(body) + offset, block, n);
      offset += n;
    }
    return sum == h.checksum;
  }
public:
  // 0 = genuinely new filesystem, -1 = corrupt existing checkpoints (fail closed).
  int load(void* body, size_t capacity) {
    generation = 0; bank = -1;
    Header h[2]; bool valid[2];
    for (int i = 0; i < 2; ++i) valid[i] = verify(paths[i], h[i], nullptr, capacity);
    if (!valid[0] && !valid[1])
      return LittleFS.exists(paths[0]) || LittleFS.exists(paths[1]) ? -1 : 0;
    bank = !valid[0] ? 1 : !valid[1] ? 0 : static_cast<int32_t>(h[1].generation - h[0].generation) > 0 ? 1 : 0;
    generation = h[bank].generation;
    return verify(paths[bank], h[bank], body, capacity) ? static_cast<int>(h[bank].size) : -1;
  }
  bool commit(const void* body, size_t size) {
    Header h{0x43454d34, generation + 1, static_cast<uint32_t>(size), 0};
    h.checksum = crc(static_cast<const uint8_t*>(body), size,
                     crc(reinterpret_cast<const uint8_t*>(&h), offsetof(Header, checksum)));
    File file = LittleFS.open("/alerts.tmp", "w");
    if (!file) return false;
    bool complete = file.write(reinterpret_cast<const uint8_t*>(&h), sizeof(h)) == sizeof(h) &&
                    file.write(static_cast<const uint8_t*>(body), size) == size;
    file.flush(); file.close();
    Header checked;
    if (!complete || !verify("/alerts.tmp", checked, nullptr, size)) return false;
    int target = bank == 0 ? 1 : 0;
    // Never remove the current committed bank. A reset here leaves it recoverable.
    if (LittleFS.exists(paths[target]) && !LittleFS.remove(paths[target])) return false;
    if (!LittleFS.rename("/alerts.tmp", paths[target])) return false;
    bank = target; generation = h.generation;
    return true;
  }
};
}
