#include "Protocol.h"
#include "State.h"
#include <cassert>
#include <cstdio>
#include <initializer_list>
using namespace sz;
int main() {
  B key[32] = {1};
  Frame f, g;
  Packet p{1, 2, 3, 0, 1, 1, {{4, 5, 6, 7, -550, 3700, 52, 0}}}, q{};
  p.encode(f);
  assert(f.n == 37 && f.seal(key, 7, 8));
  for (int i = 0; i < f.n; i++)
    printf("%02x", f.data[i]);
  puts("");
  for (int i = 0; i < f.n; i++) {
    assert(!g.open(f.data, i, key, 7, 8));
    f.data[i] ^= 1;
    assert(!g.open(f.data, f.n, key, 7, 8));
    f.data[i] ^= 1;
  }
  assert(!g.open(f.data, f.n, key, 8, 7));
  assert(g.open(f.data, f.n, key, 7, 8) && q.decode(g) &&
         q.samples[0].temp == -550);
  for (B n : {0, 10, 255}) {
    g.pos = 2;
    g.data[18] = n;
    assert(!q.decode(g));
  }
  assert(capacity(200, 0) == 10 && per == 9);
  Config v;
  f.begin(JOIN_ACCEPT);
  f.writeConfig(v);
  f.pos = 2;
  assert(f.readConfig().valid() && f.done());
  v.sample = 0;
  assert(!v.valid());
  const char *gold = "010301000000020000000300000000000100010400000005000000060"
                     "00700dafd740e3400559eb5bff8259e2119d3acc30be22193";
  p.encode(f);
  assert(f.seal(key, 7, 8));
  for (int i = 0; i < 53; i++) {
    char hex[3];
    snprintf(hex, sizeof hex, "%02x", f.data[i]);
    assert(!strncmp(hex, gold + 2 * i, 2));
  }
  Duty d{};
  d.reset(1);
  assert(!d.take(3600, 1, 50));
  assert(d.take(3661, 180000, 50));
  assert(!d.take(7260, 1, 50));
  assert(d.take(7320, 1, 50));
  assert(!d.take(10, 1, 50));
  Retained r{};
  r.magic = 0x535a0001;
  r.generation = 9;
  Sample s{};
  s.battery = 9;
  assert(r.append(s) && r.urgent);
  r.urgent = false;
  assert(r.append(s) && !r.urgent);
  for (int i = 2; i < groups * per; i++)
    assert(r.append(s));
  assert(!r.append(s) && r.missed == 1 && r.urgent);
  r.freeze();
  r.save();
  assert(r.valid() && r.packets[1].index == 1);
  r.packets[1].size = 0;
  assert(!r.valid());
  Identity id{1, 2, 3, 4, 5};
  Receipt ack{id, ALL_RECEIVED, 1};
  assert(ack.confirms(id));
  id.gen++;
  assert(!ack.confirms(id));
  assert(settle(false, true, true) == Destination::Rtc &&
         settle(true, false, false) == Destination::Rtc);
  assert(settle(true, true, false) == Destination::Remove &&
         settle(true, false, true) == Destination::Flash);
  assert(next(902, 5, 60) == 905);
  printf("RTC state %zu bytes\n", sizeof r);
}
