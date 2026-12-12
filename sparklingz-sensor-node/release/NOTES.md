# Sparklingz Sensor v1.3.1 — USB power, no battery divider

This is the normal sampling and reporting firmware for the XIAO ESP32-S3 + Wio-SX1262. Only battery monitoring is disabled. Leave GPIO4 disconnected. Use stable USB power. There is no software undervoltage protection in this build. No changes to master, protocol, duty-cycle safeguards, commissioning or sleep schedule.

Battery fields are zero placeholders. Sample flags bit 3 means unavailable. Ignore 0% in status or registration records. Calibration returns BATTERY_DISABLED. To restore the original checks after installing the divider set SPARKLINGZ_BATTERY_DIVIDER to 1 in src/modules/sparklingz/sensor/Board.h and rebuild.

For an existing Sparklingz sensor with the original app0 partition layout, flash only the app while in BOOT mode. Reset loses volatile RTC samples. Keep the original NVS and filesystem.

    python -m esptool --chip esp32s3 --port /dev/ttyACM0 write_flash 0x10000 sparklingz-sensor.app.bin

Use factory and LittleFS images only for blank boards. The cold-start TX guard is 61 minutes. This firmware does not implement the temporary bench-only PING command.

ESP32-S3 build and host tests passed with simulated inputs. Physical radio and board behavior remain unverified.
