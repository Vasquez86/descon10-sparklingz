#pragma once
static bool present = true, stuck = false, bad = false;
struct OneWire {
  uint8_t buf[9] = {0x28, 0xff, 75, 70, 0x3f, 0xff, 0, 0, 0};
  int index = 0;
  explicit OneWire(int p) {
    assert(p == 43 && level[44]);
    buf[8] = crc8(buf, 8) ^ bad;
  }
  static uint8_t crc8(uint8_t *p, int n) {
    uint8_t c = 0;
    while (n--) {
      c ^= *p++;
      for (int i = 0; i < 8; i++)
        c = (c >> 1) ^ ((c & 1) ? 0x8c : 0);
    }
    return c;
  }
  bool search(uint8_t *r) {
    memset(r, 0, 8);
    r[0] = 40;
    r[7] = crc8(r, 7);
    return present;
  }
  bool reset() { return present; }
  void select(uint8_t *) {}
  void write(int) {}
  int read_bit() { return !stuck; }
  int read() { return buf[index++]; }
  void depower() {}
};
