# Sparklingz Sensor Node — specification v1.3

**v1.3.1 USB power** — GPIO4 battery monitoring is disabled. Leave GPIO4 open. See [release notes](release/NOTES.md) for update and reactivation instructions.

Experimental firmware for **Seeed XIAO ESP32-S3 + Wio-SX1262 B2B**, 8 MB,
EU_868 MEDIUM_FAST. See UPSTREAM.md and docs/TEST_PLAN.md before deployment.
Use a suitable antenna and confirm local regulations before enabling a radio.
The two role folders are independent. Build inside this directory only.

## USB boot recovery (source revision)

The normal XIAO environment now uses TinyUSB (USB mode 0), like upstream
2.7.26. Cold boots allow up to eight seconds for host enumeration. The
sensor's timer wake path does not wait. Holding the user button during sensor
reset forces service mode until reset; a detected host prevents sensor sleep.
Stock Power FSM sleep/shutdown requests are disabled for these Sparklingz roles.
The master never uses the sensor deep-sleep path.

Boot traces identify the last initialization stage and include the reset reason
when USB is available. GPIO48 is on during cold boot and off after READY.
Existing release binaries predate this source change; do not mistake them for
a new build. Build with PlatformIO, then flash the resulting application with
esptool directly in ROM download mode (see the boot recovery guide at repo root).
Do not erase or overwrite LittleFS when updating a provisioned device.

## Build and test

Linux, Python 3.12, git, g++, OpenSSL development headers and Internet
access to GitHub, PyPI and the PlatformIO registry are required.

    python3 -m venv .venv
    . .venv/bin/activate
    python -m pip install platformio==6.1.19
    pio run -e seeed-xiao-s3 -j4
    bash tools/test-native.sh

In the prepared cloud shell, use the existing environment instead of creating
a venv. Run these commands from either role folder.

    . /workspace/.mesh-env/bin/activate
    export PLATFORMIO_CORE_DIR=/workspace/.platformio
    export REQUESTS_CA_BUNDLE=/etc/ssl/certs/ca-certificates.cr
    pio run -e seeed-xiao-s3 -j4

The explicit -e is mandatory. The inherited default is a different board.
The stock build name is identical for both roles. Never mix binaries.
The supplied release folder contains role-labelled images and SHA256SUMS.
With both sibling projects and original present, run bash tools/check-pair.sh
and python3 tools/test-pair.py. The latter uses simulated disk and radio.

## Flash on a test bench

First back up any device containing data. On a **blank** device initialize
LittleFS once with the command below. It replaces the entire filesystem.
Never run uploadfs during ordinary updates. Auto-format is disabled.

    pio run -e seeed-xiao-s3 -t uploadfs --upload-port /dev/ttyACM0

Upload the application and open USB CDC, replacing the port as appropriate.

    pio run -e seeed-xiao-s3 -t upload --upload-port /dev/ttyACM0
    pio device monitor -p /dev/ttyACM0 -b 115200

The factory image includes the bootloader and partitions. It does not include
the filesystem. No device was flashed in the cloud. A hardware reset loses
volatile samples. Do not disconnect a sensor holding undelivered RTC data.

## Wiring and commissioning

Master uses USB power, antenna and B2B radio only. Sensor uses the same B2B
radio plus GPIO1 capacitive, GPIO4 optional battery divider, GPIO5 resistive input,
GPIO6 excitation through 10 kΩ, GPIO43 DS18B20, GPIO44 active-high switch
with external pulldown. Reserve GPIO2/3. Verify board pinout, switch and
voltage limits before connecting. See the sensor wiring guide.

1. Generate a random 32-byte channel key and independent random 32-byte key
   per sensor offline. Use hexadecimal text only over trusted local USB.
2. Send !PROVISION channelKey to the master and reboot it. Send
   !GET_MASTER_STATUS and record the decimal master ID. Set !SET_MASTER_TIME
   followed by current Unix time. Confirm nonzero filesystem capacity.
3. Hold sensor GPIO21 low at reset for a five-minute service session. Release
   the button and send !STATUS. Record its decimal ID. Send
   !PROVISION masterId channelKey sensorKey and verify @SZ OK.
4. On master send !ENABLE_COMMISSIONING then !ADD_NODE sensorId sensorKey.
   Restart the sensor with GPIO21 released. The master and sensor both
   conservatively inhibit TX for 61 minutes on lost duty history. Keep power
   stable. Reopen commissioning if it expires before join.
5. Check !GET_NODES, close with !DISABLE_COMMISSIONING after enrollment.
   Check !GET_PENDING_SAMPLES after scheduled reports. Do not acknowledge
   host storage until the host has saved the rows durably.

## Limits

No physical flash, radio, sensor accuracy, USB interoperability, RF compliance,
battery life or brownout recovery verification. Both baseline and final builds
warn about mismatched esp_aes_setkey declarations in upstream Crypto/ESP-IDF.
Validate encryption and current draw on the bench. The broadcast profile sends
one independently signed receipt per destination and packet. Master receipt
bitmaps grow with exported history. Read docs/PROTOCOL.md for wire details.

Service commands use !MEASURE, !STATUS, !REGISTRATION, !DUTY, !BACKLOG,
!CALIBRATE referenceMillivolts and !REPORT. Calibration accepts a measured
3000–4200 mV reference within 10 percent correction. Resistance from ADC counts
is an estimate. !REPORT schedules an urgent wake if registered and budgeted.
!RESET_CHALLENGE then !RESET_CONFIRM number with GPIO21 held clears Sparklingz
pairing/config/gain only. It preserves generation and backlog. This is not a
full-chip erase. See docs/HARDWARE.md, WIRING.md, STORAGE.md and POWER_MANAGEMENT.md.

For a blank 8 MB board only, the equivalent prebuilt images can be written
with esptool 4.11.0. This **replaces the filesystem and partition table**.
Never use this for an update containing pending data.

    cd release
    sha256sum -c SHA256SUMS
    python -m esptool --chip esp32s3 --port /dev/ttyACM0 write_flash 0x0 sparklingz-sensor.factory.bin 0x670000 sparklingz-sensor.littlefs.bin

