#pragma once
#include "../common/State.h"
#include <Arduino.h>
#include <OneWire.h>
namespace SparklingzPins {
constexpr int CAPACITIVE_ADC = 1, RESERVED_ADC = 2, RESERVED_STRAPPING = 3,
              BATTERY_ADC = 4, RESISTIVE_ADC = 5, RESISTIVE_EXCITE = 6,
              ONEWIRE_DATA = 43, SENSOR_POWER = 44, USER_BUTTON = 21,
              USER_LED = 48;
}
namespace sz {
using namespace SparklingzPins;
// USB-powered boards without the external GPIO4 divider.
#ifndef SPARKLINGZ_BATTERY_DIVIDER
#define SPARKLINGZ_BATTERY_DIVIDER 0
#endif
constexpr bool hasDivider = SPARKLINGZ_BATTERY_DIVIDER != 0;
inline bool batteryBlocksRadio(const Sample &s, W critical) {
  return hasDivider && ((s.flags & 8) || s.mv < critical);
}
static U batteryGain = 1000000;
inline void off() {
  digitalWrite(SENSOR_POWER, LOW);
  pinMode(SENSOR_POWER, OUTPUT);
  digitalWrite(SENSOR_POWER, LOW);
  for (int p : {ONEWIRE_DATA, RESISTIVE_EXCITE, RESISTIVE_ADC, CAPACITIVE_ADC})
    pinMode(p, INPUT);
  if constexpr (hasDivider) pinMode(BATTERY_ADC, INPUT);
}
inline W adc(int p, bool mv = false) {
  analogSetPinAttenuation(p, mv ? ADC_2_5db : ADC_11db);
  analogRead(p);
  delay(2);
  W a[9];
  for (int i = 0; i < 9; i++) {
    W v = mv ? analogReadMilliVolts(p) : analogRead(p);
    int j = i;
    while (j && a[j - 1] > v) {
      a[j] = a[j - 1];
      --j;
    }
    a[j] = v;
    delayMicroseconds(150);
  }
  return a[4];
}
inline Sample measure(U stamp, bool synced) {
  Sample s{};
  s.time = stamp;
  s.flags = synced ? 0 : 32;
  off();
  analogReadResolution(12);
  digitalWrite(SENSOR_POWER, HIGH);
  delay(15);
  OneWire wire(ONEWIRE_DATA);
  B rom[8], scratch[9];
  bool found = wire.search(rom) && rom[0] == 0x28 &&
               OneWire::crc8(rom, 7) == rom[7] && wire.reset();
  if (found) {
    wire.select(rom);
    wire.write(0x4e);
    wire.write(75);
    wire.write(70);
    wire.write(0x3f);
    found = wire.reset();
    if (found) {
      wire.select(rom);
      wire.write(0x44);
    }
  }
  U start = millis();
  delay(80);
  s.cap = adc(CAPACITIVE_ADC);
  if (!s.cap || s.cap >= 4095)
    s.flags |= 1;
  pinMode(RESISTIVE_EXCITE, OUTPUT);
  digitalWrite(RESISTIVE_EXCITE, HIGH);
  s.res = adc(RESISTIVE_ADC);
  digitalWrite(RESISTIVE_EXCITE, LOW);
  pinMode(RESISTIVE_EXCITE, INPUT);
  if (!s.res || s.res >= 4095)
    s.flags |= 2;
  if constexpr (hasDivider) {
    s.mv = (U(adc(BATTERY_ADC, true)) * 133 + 16) / 33;
    s.mv = (uint64_t(s.mv) * batteryGain + 500000) / 1000000;
    if (s.mv < 2400 || s.mv > 4300)
      s.flags |= 8;
    else
      s.battery = constrain((int(s.mv) - 3200) / 10, 0, 100);
  } else {
    s.flags |= 8; // No reading. Zero-initialized mV and percent are unavailable.
  }
  s.flags |= 4;
  if (found) {
    while (millis() - start < 220 && !wire.read_bit())
      delay(2);
    if (millis() - start < 220 && wire.reset()) {
      wire.select(rom);
      wire.write(0xbe);
      for (auto &v : scratch)
        v = wire.read();
      int raw = int16_t(scratch[0] | scratch[1] << 8);
      if (OneWire::crc8(scratch, 8) == scratch[8] && scratch[4] == 0x3f &&
          raw != -127 * 16 && raw != 85 * 16 && raw >= -55 * 16 &&
          raw <= 125 * 16) {
        s.temp = raw * 100 / 16;
        s.flags &= ~4;
      }
    }
  }
  wire.depower();
  off();
  return s;
}
} // namespace sz
