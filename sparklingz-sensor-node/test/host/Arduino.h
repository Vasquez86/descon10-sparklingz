#pragma once
#include <algorithm>
#include <cassert>
#include <cstdint>
constexpr int LOW = 0, HIGH = 1, INPUT = 0, OUTPUT = 1, ADC_2_5db = 2,
              ADC_11db = 11;
static unsigned ticks, reads, batteryReads, batteryModes;
static int mode[49], level[49], capValue = 1130;
static void pinMode(int pin, int m) {
  assert(pin != 2 && pin != 3);
  if (pin == 4) ++batteryModes;
  mode[pin] = m;
}
static void digitalWrite(int pin, int v) { level[pin] = v; }
static unsigned millis() { return ticks; }
static void delay(int ms) { ticks += ms; }
static void delayMicroseconds(int us) { assert(us > 0); }
static void analogSetPinAttenuation(int, int) {}
static void analogReadResolution(int n) { assert(n == 12); }
static int analogRead(int pin) {
  if (pin == 4) ++batteryReads;
  assert(level[44]);
  if (pin == 5)
    assert(level[6]);
  if (pin == 1)
    return ++reads % 4 ? capValue : 0;
  return 1500;
}
static int analogReadMilliVolts(int pin) {
  ++batteryReads;
  assert(pin == 4);
  return 930;
}
static int constrain(int n, int a, int b) { return std::clamp(n, a, b); }
