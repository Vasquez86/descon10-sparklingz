#pragma once
#include <stddef.h>
#include <stdint.h>
#include <string.h>
#ifdef ESP32
#include <mbedtls/md.h>
#else
#include <openssl/hmac.h>
#endif
namespace sz {
using U = uint32_t;
using B = uint8_t;
using W = uint16_t;
enum Type : B {
  JOIN_REQUEST = 1,
  JOIN_ACCEPT,
  SENSOR_DATA,
  REPORT_END,
  ACK_CONFIG,
  BROADCAST_ACK_CONFIG,
  LOW_BATTERY_ALERT,
  CONFIG_REQUEST,
  TIME_SYNC,
  REPORT_MANIFEST,
  STATUS,
  CONFIG_APPLIED
};
enum Ack : B { ALL_RECEIVED, PARTIAL_RECEIVED, NONE_RECEIVED };
constexpr int limit = 200, tag = 16, header = 19, width = 18;
constexpr int capacity(int budget, int overhead) {
  return budget < header + overhead ? 0 : (budget - header - overhead) / width;
}
constexpr int per = capacity(limit, tag);
struct Sample {
  U id, time;
  W cap, res;
  int16_t temp;
  W mv;
  B battery, flags;
};
struct Config {
  U version = 1, epoch = 0, sample = 60, start = 0, report = 900, offset = 0,
    slot = 25, window = 60, utc = 0;
  B low = 10;
  W critical = 3300, duty = 50;
  bool valid() const {
    return version && sample >= 10 && sample <= 86400 && report >= sample &&
           report <= 86400 && (report + sample - 1) / sample <= 180 &&
           offset < report && slot >= 5 && slot <= report - offset &&
           window >= 60 && window <= 300 && low <= 100 && critical >= 2800 &&
           critical <= 4200 && duty && duty <= 50;
  }
};
struct Frame {
  B data[limit]{};
  int n = 0, pos = 0;
  bool ok = true;
  void put(U v, int k = 4) {
    if (n + k > limit) {
      ok = false;
      return;
    }
    while (k--) {
      data[n++] = v;
      v >>= 8;
    }
  }
  U get(int k = 4) {
    if (pos + k > n) {
      ok = false;
      return 0;
    }
    U v = 0;
    for (int i = 0; i < k; i++)
      v |= U(data[pos++]) << (8 * i);
    return v;
  }
  void begin(Type t) {
    n = pos = 0;
    ok = true;
    put(1, 1);
    put(t, 1);
  }
  void write(const Sample &s) {
    put(s.id);
    put(s.time);
    put(s.cap, 2);
    put(s.res, 2);
    put(W(s.temp), 2);
    put(s.mv, 2);
    put(s.battery, 1);
    put(s.flags, 1);
  }
  Sample read() {
    Sample s{};
    s.id = get();
    s.time = get();
    s.cap = get(2);
    s.res = get(2);
    s.temp = int16_t(get(2));
    s.mv = get(2);
    s.battery = get(1);
    s.flags = get(1);
    ok &= s.id && s.battery <= 100 && !(s.flags & 192) && s.cap <= 4095 &&
          s.res <= 4095;
    return s;
  }
  void writeConfig(const Config &v) {
    put(v.version);
    put(v.epoch);
    put(v.sample);
    put(v.start);
    put(v.report);
    put(v.offset);
    put(v.slot);
    put(v.window);
    put(v.utc);
    put(v.low, 1);
    put(v.critical, 2);
    put(v.duty, 2);
  }
  Config readConfig() {
    Config v;
    v.version = get();
    v.epoch = get();
    v.sample = get();
    v.start = get();
    v.report = get();
    v.offset = get();
    v.slot = get();
    v.window = get();
    v.utc = get();
    v.low = get(1);
    v.critical = get(2);
    v.duty = get(2);
    ok &= v.valid();
    return v;
  }
  bool mac(const B *key, U from, U to, B *out) const {
    B input[limit + 8];
    if (!ok || n < 2 || n > limit - tag || !from || !to)
      return false;
    for (int i = 0; i < 4; i++) {
      input[i] = from >> (8 * i);
      input[i + 4] = to >> (8 * i);
    }
    memcpy(input + 8, data, n);
#ifdef ESP32
    return mbedtls_md_hmac(mbedtls_md_info_from_type(MBEDTLS_MD_SHA256), key,
                           32, input, n + 8, out) == 0;
#else
    return HMAC(EVP_sha256(), key, 32, input, n + 8, out, nullptr) != nullptr;
#endif
  }
  bool seal(const B *k, U from, U to) {
    B h[32];
    if (!mac(k, from, to, h))
      return false;
    memcpy(data + n, h, tag);
    n += tag;
    return true;
  }
  bool open(const B *p, int len, const B *k, U from, U to) {
    if (len < 2 + tag || len > limit || p[0] != 1 || p[1] < 1 || p[1] > 12)
      return false;
    n = len - tag;
    pos = 2;
    ok = true;
    memcpy(data, p, n);
    B h[32];
    if (!mac(k, from, to, h))
      return false;
    volatile B diff = 0;
    for (int i = 0; i < tag; i++)
      diff |= h[i] ^ p[n + i];
    return diff == 0;
  }
  bool done() const { return ok && pos == n; }
};
struct Packet {
  U gen, id, batch;
  W index, count;
  B size;
  Sample samples[per];
  U captured[per]{}; // Local RTC seconds, never serialized.
  void encode(Frame &f) const {
    f.begin(SENSOR_DATA);
    f.put(gen);
    f.put(id);
    f.put(batch);
    f.put(index, 2);
    f.put(count, 2);
    f.put(size, 1);
    if (!size || size > per) {
      f.ok = false;
      return;
    }
    for (int i = 0; i < size; i++)
      f.write(samples[i]);
  }
  bool decode(Frame &f) {
    gen = f.get();
    id = f.get();
    batch = f.get();
    index = f.get(2);
    count = f.get(2);
    size = f.get(1);
    if (f.data[1] != SENSOR_DATA || !gen || !id || !batch || index >= count ||
        !size || size > per || f.n != header + size * width)
      return false;
    for (int i = 0; i < size; i++) {
      samples[i] = f.read();
      if (i && samples[i].id <= samples[i - 1].id)
        return false;
    }
    return f.done();
  }
};
} // namespace sz
