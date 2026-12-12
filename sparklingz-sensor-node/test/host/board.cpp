#include "Board.h"
int main() {
  for (int i = 0; i < 5; i++) {
    bad = i == 1;
    stuck = i == 2;
    present = i != 3;
    capValue = i == 4 ? 4095 : 1130;
    auto s = sz::measure(15, true);
    assert(s.cap == capValue && s.res == 1500 && s.mv == 3748 &&
           s.battery == 54);
    assert(s.flags == (i == 4 ? 1 : i ? 4 : 0));
    if (!(s.flags & 4))
      assert(s.temp == -1350);
    assert(!level[44] && !level[6] && !mode[6] && !mode[43]);
  }
}
