#include "Board.h"
int main() {
  for (int i = 0; i < 5; i++) {
    bad = i == 1;
    stuck = i == 2;
    present = i != 3;
    capValue = i == 4 ? 4095 : 1130;
    auto s = sz::measure(15, true);
    assert(s.cap == capValue && s.res == 1500);
    int errors = i == 4 ? 1 : i ? 4 : 0;
    if (sz::hasDivider) {
      assert(batteryModes && batteryReads);
      assert(s.mv == 3748 && s.battery == 54 && s.flags == errors);
      assert(!sz::batteryBlocksRadio(s, 3300));
      assert(sz::batteryBlocksRadio(s, 3800));
      auto invalid = s;
      invalid.flags |= 8;
      assert(sz::batteryBlocksRadio(invalid, 3300));
    } else {
      assert(!batteryModes && !batteryReads);
      assert(!s.mv && !s.battery && s.flags == (errors | 8));
      assert(!sz::batteryBlocksRadio(s, 3300));
      sz::Retained rtc{};
      assert(rtc.append(s) && !rtc.low && !rtc.urgent);
      rtc.generation = 1;
      rtc.freeze();
      sz::Frame frame;
      rtc.packets[0].encode(frame);
      assert(frame.ok && frame.data[36] == s.flags);
    }
    if (!(s.flags & 4))
      assert(s.temp == -1350);
    assert(!level[44] && !level[6] && !mode[6] && !mode[43]);
  }
}
