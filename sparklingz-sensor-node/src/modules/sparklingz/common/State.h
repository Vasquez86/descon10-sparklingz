#pragma once
#include "Protocol.h"
namespace sz {
inline U crc(const void *p, size_t n) {
  U x = ~0U;
  auto a = static_cast<const B *>(p);
  while (n--) {
    x ^= *a++;
    for (int i = 0; i < 8; i++)
      x = (x >> 1) ^ ((x & 1) ? 0xedb88320U : 0);
  }
  return ~x;
}
inline U next(U now, U epoch, U period) {
  return now < epoch ? epoch : now + period - (now - epoch) % period;
}
struct Duty {
  U minute, unlock, bins[61];
  void reset(U sec) {
    memset(this, 0, sizeof(*this));
    minute = sec / 60;
    unlock = sec + 3660;
  }
  U available(U sec, U target) {
    U m = sec / 60;
    if (m < minute)
      reset(sec);
    if (m - minute >= 61) {
      memset(bins, 0, sizeof bins);
      minute = m;
    }
    while (minute < m)
      bins[(++minute) % 61] = 0;
    if (sec < unlock || target > 50)
      return 0;
    U sum = 0;
    for (auto v : bins)
      sum += v;
    return target * 3600 > sum ? target * 3600 - sum : 0;
  }
  bool take(U sec, U ms, U target) {
    if (!ms || ms > available(sec, target))
      return false;
    bins[minute % 61] += ms;
    return true;
  }
};
struct Identity {
  U node, gen, report, batch, packet;
  void write(Frame &f) const {
    f.put(node);
    f.put(gen);
    f.put(report);
    f.put(batch);
    f.put(packet);
  }
  void read(Frame &f) {
    node = f.get();
    gen = f.get();
    report = f.get();
    batch = f.get();
    packet = f.get();
  }
  bool matches(const Identity &b) const {
    return node == b.node && gen == b.gen && report == b.report &&
           batch == b.batch && packet == b.packet;
  }
};
struct Receipt {
  Identity who;
  B status, bits;
  bool confirms(const Identity &expected) const {
    return who.matches(expected) && bits == 1 && status == ALL_RECEIVED;
  }
};
enum class Destination { Rtc, Flash, Remove };
inline Destination settle(bool attempted, bool confirmed, bool committed) {
  if (!attempted)
    return Destination::Rtc;
  if (confirmed)
    return Destination::Remove;
  return committed ? Destination::Flash : Destination::Rtc;
}
constexpr int groups = 22;
struct Retained {
  U reportCounter, magic, generation, sampleId, packetId, batchId, nextSample,
      nextReport, missed, joinAfter, backoff, clockBase, clockMono;
  Config cfg;
  Duty duty;
  bool low, urgent, inhibit, applied;
  B used;
  Packet packets[groups];
  U check;
  void save() { check = crc(this, offsetof(Retained, check)); }
  bool valid() const {
    return magic == 0x535a0001 && used <= groups && generation && cfg.valid() &&
           check == crc(this, offsetof(Retained, check));
  }
  U utc(U mono) const {
    return clockBase ? clockBase + mono - clockMono : mono;
  }
  int count() const {
    int n = 0;
    for (int i = 0; i < used; i++)
      n += packets[i].size;
    return n;
  }
  bool append(Sample s, U captured = 0) {
    if (!used || packets[used - 1].size == per || packets[used - 1].batch) {
      if (used == groups) {
        missed++;
        return false;
      }
      auto &p = packets[used++];
      p = {};
      p.gen = generation;
      p.id = ++packetId;
    }
    s.id = ++sampleId;
    auto &p = packets[used - 1];
    p.captured[p.size] = captured;
    p.samples[p.size++] = s;
    if (!(s.flags & 8)) {
      if (!low && s.battery < cfg.low) {
        low = true;
        urgent = true;
      } else if (s.battery >= cfg.low + 3)
        low = false;
    }
    if (count() * 100 >= 95 * groups * per || used == groups)
      urgent = true;
    return true;
  }
  void freeze() {
    int first = used;
    while (first && !packets[first - 1].batch)
      --first;
    if (first < used) {
      ++batchId;
      for (int i = first; i < used; i++) {
        auto &p = packets[i];
        p.batch = batchId;
        p.index = i - first;
        p.count = used - first;
      }
    }
  }
};
static_assert(sizeof(Retained) <= 6144, "RTC budget exceeded");
} // namespace sz
