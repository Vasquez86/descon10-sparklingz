# Sparklingz USB boot recovery

This change is based on the existing 2.7.23 fork. It adopts the XIAO USB mode
from the stable 2.7.26 reference; it is not a full upstream rebase.

## Build release applications, not PlatformIO upload

From the repository root, with PlatformIO and esptool installed:

```bash
bash tools/build-boot-release.sh
```

This creates separate app images, image-info and checksums under each node's
`release-boot-fix/` folder. The existing committed release binaries remain
unchanged. The script never writes a device. No full-chip erase is needed
when updating an existing compatible Sparklingz installation with active app0.
Back up existing data before any flash operation.

For one connected board, close serial monitors, hold BOOT, press/release
RESET, release BOOT, and run `python -m serial.tools.list_ports -v`.
Use the port shown, not a hardcoded ACM number. Example (master):

```bash
cd sparklingz-master-node/release-boot-fix
sha256sum -c SHA256SUMS
python -m esptool --chip esp32s3 --port /dev/ttyACM1 --baud 115200 \
  --before no_reset --after no_reset write_flash 0x10000 sparklingz-master.app.bin
```

Use the sensor folder and sensor filename for the sensor. This app-only
command requires the existing compatible partition table and active app0.
It does not initialize a blank device or repair a corrupt filesystem.
Press RESET, rediscover the port, and connect a monitor at 115200 baud.
For a blank device, install the correct factory and LittleFS images separately;
do not use the old binaries as proof that this revision was built.

## Bench acceptance

- Original 2.7.26 release: boot with/without B2B radio and antenna. Confirm USB.
- ROM download mode: compare `lsusb` and ACM port with/without radio. If ROM
  USB fails only with radio, stop firmware debugging and check board hardware.
- Master: verify READY and response to `!GET_PROTOCOL_VERSION` (newline);
  remains available beyond 5 minutes, with and without radio.
- Sensor: cold boot with USB host; `!STATUS` (newline); remains awake while
  mounted. Forced service with GPIO21 held during reset. On a charger without
  data, verify deep sleep; timer wakes must not wait eight seconds or initialize
  radio/filesystem unnecessarily.
- Confirm filesystem capacity, RTC retention, duty-cycle persistence and
  authenticated ACK/backlog behavior with the existing regression tests.
- Boot diagnostics: last stage is retained across non-power-on resets; early
  messages can be lost before host enumeration. GPIO48 only indicates boot vs
  ready, not the exact failing stage. No hardware validation is implied.
