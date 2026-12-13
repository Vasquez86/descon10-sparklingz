#pragma once
#include <Arduino.h>
#if ARDUINO_USB_MODE
#include <HWCDC.h>
#else
#include <esp32-hal-tinyusb.h>
#endif

namespace sz {
inline bool usbHostPresent() {
#if ARDUINO_USB_MODE
  return HWCDC::isPlugged();
#else
  return tud_mounted();
#endif
}
} // namespace sz
