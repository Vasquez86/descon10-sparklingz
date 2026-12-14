# Sparklingz | Soil monitoring over Meshtastic

Sparklingz collects soil measurements in the field and displays them on a Linux computer. The sensor takes a sample every **10 seconds** and schedules one report every **60 seconds**. A USB-connected Meshtastic receiver delivers the reports to the Python dashboard. The dashboard stores the raw history and estimates soil water pressure from calibration data and local soil maps.

**Start here:** [Try the demo](#1-install-the-linux-tools-and-try-the-demo) · [Wire the sensor](#2-assemble-the-hardware) · [Flash](#3-install-the-firmware) · [Pair](#4-configure-the-receiver-and-pair-the-sensor) · [Run](#5-receive-live-data) · [Calibrate](#6-calibrate-and-interpret-the-charts) · [Build](#7-build-from-source) · [Troubleshoot](#8-troubleshooting)

## System overview

```text
Capacitive probe ─┐
Soil electrodes ──┼─ XIAO sensor + Wio ── LoRa ── stock Meshtastic receiver + Wio
DS18B20 ──────────┘                                         │ USB
                                                     Python dashboard
                                                   /        │        \
                                          SQLite history  Charts   Soil rasters
```

| Component | Purpose |
| --- | --- |
| [monitor](monitor/) | Live dashboard, pairing utility, single-sensor viewer, tests and prebuilt sensor application |
| [sparklingz-sensor-node](sparklingz-sensor-node/) | Custom sensor firmware based on Meshtastic 2.7.23. Pairing selects MONITOR mode. |
| [zip-2.7.26.54e0d8d](zip-2.7.26.54e0d8d/) | Stock Meshtastic release files. The receiver in this guide runs the Seeed XIAO ESP32-S3 build. |
| [soil-data](soil-data/) | EU-SoilHydroGrids GeoTIFF tiles for 20 areas. No separate download is needed for covered locations. |
| [usb-test](usb-test/) | USB diagnostics for the custom firmware |
| [sparklingz-master-node](sparklingz-master-node/) | Alternative custom gateway using a separate protocol. Its companion firmware and `!PROVISION` workflow are documented in the role folders. Keep the stock receiver for the Python dashboard. |
| [meshtastic-firmware-master](meshtastic-firmware-master/), `stable` | Upstream references. The optional `stable` submodule is unnecessary for this guide. |

## 1. Install the Linux tools and try the demo

Use Ubuntu 24.04 or a similar Linux system with Python 3.12. Run these commands in Bash. If you already have the project, change into its directory and run `git pull --ff-only` instead of cloning. Adapt the project path throughout if necessary.

```bash
sudo apt update
sudo apt install git python3 python3-venv python3-tk g++ libssl-dev
git clone https://github.com/Vasquez86/descon10-sparklingz.git "$HOME/Sparklingz"
cd "$HOME/Sparklingz"
python3 -m venv "$HOME/.venvs/sparklingz"
source "$HOME/.venvs/sparklingz/bin/activate"
python -m pip install --upgrade pip
python -m pip install -r monitor/requirements-dashboard.txt 'esptool>=5,<6'
cd monitor
python dashboard.py --demo
```

Use a fresh environment outside the checkout. The checked-in `sz-monitor/` directory contains machine-specific paths. Do not activate it or install packages into it.

**Expected result:** Three simulated nodes appear. Select a row to see the two charts. The terminal prints the detected soil folder. Demo readings and calibration are synthetic. The demo uses real soil maps when available and otherwise simulates the soil too. Demo edits disappear when you close the window. OpenStreetMap tiles require Internet access and reveal the displayed area to the tile provider. Local calculations and manual coordinate entry work without map tiles.

Close the demo. In each new terminal, start with these commands.

```bash
source "$HOME/.venvs/sparklingz/bin/activate"
cd "$HOME/Sparklingz/monitor"
python -m serial.tools.list_ports -v
```

Connect one board at a time during installation. Replace `/dev/ttyACM0` with the actual port after each USB change. Close other serial monitors, browser flashers and Meshtastic clients first. On Ubuntu, if the port belongs to `dialout` and access is denied, run `sudo usermod -aG dialout "$USER"` and log out and back in.

## 2. Assemble the hardware

Use two **Seeed Studio XIAO ESP32-S3 boards with 8 MB flash**, each with a Wio-SX1262 board-to-board radio and suitable LoRa antenna. Use a USB-C data cable for programming and the receiver, and a stable USB supply for field testing. This profile uses **EU_868 / MEDIUM_FAST**. Operate only where permitted and observe local power and airtime limits.

Disconnect power before assembly. Align the B2B connectors and attach each LoRa antenna before powering the radio. Keep the receiver free of probes. Leave the sensor harness disconnected during factory installation. Stock firmware may use these GPIOs for other peripherals.

| Sensor board label | ESP32-S3 GPIO | Connection |
| --- | ---: | --- |
| D0 | 1 | Capacitive probe analog output (AO) |
| D1, D2 | 2, 3 | Reserved. Leave open. |
| D3 | 4 | Battery divider disabled in the supplied application. Leave open. |
| D4 | 5 | Resistive measurement junction |
| D5 | 6 | Pulsed excitation through a 10 kΩ resistor |
| D6 | 43 | DS18B20 data with a 4.7 kΩ pull-up to the sensor supply |
| D7 | 44 | Active-high enable for an external high-side load switch with external pull-down |
| D8, D9, D10 | 7, 8, 9 | Reserved for LoRa SPI |
| 3V3, GND | | Supply and common ground |

```text
D5 ── 10 kΩ ──┬── electrode A ── soil ── electrode B ── GND
              └── D4

Sensor 3.3 V ──┬── DS18B20 VDD          Sensor 3.3 V ── CAP VCC
               └── 4.7 kΩ ──┬── DATA    D0 ──────────── CAP AO
D6 ─────────────────────────┘           GND ─────────── CAP GND
GND ────────────── DS18B20 GND
```

Use a three-wire DS18B20. Check whether the module already has a pull-up. For bench tests, compatible 3.3 V probes can use the 3V3 rail within its current rating. For switched operation use the load switch output for both VDD and the pull-up. D7 is a control signal only. Never feed 5 V into a GPIO. The supplied build has no battery undervoltage protection. See [sensor wiring](sparklingz-sensor-node/docs/WIRING.md).

## 3. Install the firmware

**Already running stock Meshtastic on the receiver and the current Sparklingz sensor application?** Skip to section 4. To compile your own sensor application, see section 7 first.

### A. Factory setup for a new board

The following procedure **erases the selected board**, including keys, settings and files. Back up anything you need first. Use it on a blank board or for an intentional clean installation. Use section B directly for an existing compatible sensor with active app0.

For each new board, hold **B / BOOT** while connecting USB, then release it. Alternatively, hold B, tap R / RESET and release B. Discover the ROM port. Use the bundled stock images to initialize the bootloader, partition table, application, OTA helper and filesystem. These offsets apply only to the bundled 8 MB XIAO ESP32-S3 layout in the [release manifest](zip-2.7.26.54e0d8d/firmware-seeed-xiao-s3-2.7.26.54e0d8d.mt.json).

```bash
cd "$HOME/Sparklingz/zip-2.7.26.54e0d8d"
python -m serial.tools.list_ports -v
PORT=/dev/ttyACM0
python -m esptool --chip esp32s3 --port "$PORT" flash-id
```

Confirm the board and 8 MB flash size before continuing. If the port disappears between commands, enter BOOT again and check its name.

```bash
python -m esptool --chip esp32s3 --port "$PORT" --baud 460800 write-flash --erase-all \
  0x0 firmware-seeed-xiao-s3-2.7.26.54e0d8d.factory.bin \
  0x340000 mt-esp32s3-ota.bin \
  0x670000 littlefs-seeed-xiao-s3-2.7.26.54e0d8d.bin
```

Wait for verification and reset without BOOT. **Receiver:** keep this firmware. An existing stock receiver can also be installed with the [official flasher](https://flasher.meshtastic.org/) using the Seeed XIAO ESP32-S3 target. **Sensor:** continue to B before connecting probes.

### B. Install or update the sensor application only

Connect only the sensor in BOOT mode. This writes app0 at `0x10000`. It assumes a compatible partition table, initialized filesystem and active app0. If an OTA update selected app1, establish the active slot first. A successful write to an inactive slot will not change the running application.

```bash
cd "$HOME/Sparklingz/monitor"
python -m serial.tools.list_ports -v
PORT=/dev/ttyACM0
sha256sum -c SHA256SUMS && \
python -m esptool --chip esp32s3 --port "$PORT" --baud 460800 \
  write-flash 0x10000 sparklingz-sensor.app.bin
```

The checksum should say `OK`. After verification, reset normally, wait ten seconds and check the port again. With only the sensor connected, run the following from `monitor/`.

```bash
python ../usb-test/provera.py sensor --port /dev/ttyACM0
```

Expect `OK sensor`. Disconnect power before attaching probes. You can test radio reception without probes. Floating analog inputs can produce plausible-looking random numbers.

## 4. Configure the receiver and pair the sensor

Run all commands here from `monitor/` in the activated environment. The utility uses Serbian prompts. Use a trusted local computer. Save the receiver configuration before changing a device already in service.

1. **Connect only the stock receiver** in normal mode. Run `python veza.py podesavanje /dev/ttyACM0`. Type uppercase `DA` (yes) to apply the profile. This changes primary channel 0 and radio settings. It preserves an existing valid Sparklingz key or generates a random 32-byte key.
2. **Keep the receiver connected.** Let it restart, then run `python veza.py provera /dev/ttyACM0` for a read-only check. Expect region 3, preset 4, use_preset true, automatic slot 0, zero frequency overrides and primary channel `Sparklingz` with a nonzero 32-byte key.
3. **Start pairing with the receiver still connected.** Run `python veza.py upari /dev/ttyACM0`. The utility reads the real key from the receiver.
4. **Wait for the prompt** `Priključi samo senzor` (connect only the sensor). Unplug the receiver, connect the sensor without holding BOOT, wait ten seconds, then enter its port or press Enter for `/dev/ttyACM0`. The script checks the sensor ID with `!STATUS`, transfers the key over USB using `!MONITOR`, and prints `Upareno` (paired) with the ID.
5. Reset the sensor normally and power it from a USB charger. Reconnect the receiver to the computer. Repeat steps 3–5 for each additional sensor using the same receiver. After a channel key change, pair all sensors again.

The PC stores the most recently paired ID, name and key fingerprint in `~/.config/sparklingz/monitor.json`. Keep keys and USB transcripts private. Anyone holding the shared channel key can read traffic and generate matching messages. A sender ID alone does not authenticate a sensor.

## 5. Receive live data

With the stock receiver on USB, run one viewer at a time.

```bash
cd "$HOME/Sparklingz/monitor"
python -m serial.tools.list_ports -v
python dashboard.py --port /dev/ttyACM0
```

The last paired node appears immediately. Other nodes appear when a valid primary-channel report arrives. Each row uses the sender's Meshtastic ID, even when several sensors share the text label `SZ-SENZOR-01`. Allow about a minute after startup plus radio initialization. Check that the last reception time advances and the sample count increases. To inspect the latest paired node's raw messages instead, close the dashboard and run `python gui.py --port /dev/ttyACM0`.

A report contains a label, a report counter and up to six samples in chronological order.

```text
SZ-SENZOR-01 #3 2030,1280,2310,40 2027,1275,2300,40
```

Each tuple is `CAP,RES,TEMP_centi,flags`. CAP and RES are 12-bit ADC counts. Temperature is in hundredths of a degree Celsius (2310 means 23.10 °C). Flags add together. Values 1, 2 and 4 indicate invalid CAP, RES and temperature respectively, 8 means battery measurement unavailable and 32 means clock unsynchronized. For example, 44 includes 32, 8 and 4. An unplugged probe may still produce an in-range ADC reading.

The PC estimates sample times backwards from radio reception time or the PC clock. There are no individual timestamps in the text message. MONITOR mode has no application acknowledgement or replay of missed reports. A line joining two points across a reception gap does not establish continuous coverage.

### Check the link on the bench

Power the paired sensor from a second USB data port if you want to watch sampling. A connected USB host keeps the sensor awake. Leave the receiver connected to the dashboard. In another activated terminal, identify the sensor port and open it at 115200 baud. The example assumes the receiver is ACM0 and the sensor is ACM1.

```bash
python -m serial.tools.list_ports -v
python -m serial.tools.miniterm /dev/ttyACM1 115200
```

Look for six successive `[SAMPLE]` lines and a `[TX]` event. Match the sender ID, report number and CAP values in the single-sensor viewer if needed. Exit miniterm with Ctrl+] before pairing or flashing. A USB charger without a data connection lets the sensor use its autonomous sleep path.

## 6. Calibrate and interpret the charts

Select one sensor row. Enter decimal coordinates or click the map. Verify the fields before pressing **Sačuvaj postavke senzora** (save sensor settings).

| Field | Meaning |
| --- | --- |
| Širina / Dužina | Latitude / longitude in decimal degrees, in that order |
| Dubina | Probe depth in cm, 0–200 |
| Period | Sampling interval in seconds. Use 10. This affects timestamps for future packets only. The report interval is 60 seconds. |
| CAP 1 / Vlaga 1 | First measured ADC value and corresponding known volumetric water content in percent |
| CAP 2 / Vlaga 2 | Second distinct ADC value and corresponding distinct water content in percent |
| Greška σ | Estimated standard deviation of water content in percentage points. Enter 2 for ±2 percentage points. |

Take stable readings in two samples of the same soil at different known moisture levels. Use the same probe, depth and supply as in the field. Measure reference volumetric water content independently, for example from water mass divided by water density and the known bulk sample volume. Air and water readings alone do not establish soil water percentages. Estimate σ using repeated measurements against independent references. Changing σ changes the uncertainty band, not the central estimate.

**Upper chart:** The index is 1/CAP. A falling ADC count makes the index rise. The direction of moisture change depends on the calibration. The program linearly interpolates water content between the two points in reciprocal ADC space. For example, CAP 3000 at 12% and CAP 1500 at 45% give 22% at CAP 2300. These are illustrative inputs only. Out-of-range readings are excluded from pressure calculations. RES and temperature are recorded separately for future analysis.

**Lower chart:** GPS and depth determine the local soil curve. Dashed lines show field capacity (FC) and permanent wilting point (WP) as pressures in kPa. The blue line also needs valid CAP values, both calibration points and σ. More negative pressure means water is held more tightly. The shaded band transforms water content ±1σ through the nonlinear curve. It excludes uncertainty in the map parameters. The axis switches to a symmetric logarithmic scale for widely separated thresholds. Map labels show the mean of finite pressure estimates from the last 60 minutes, regardless of chart range.

[SoilHydraulics](monitor/soil_hydraulics.py) interpolates across neighboring pixels and depth layers with `interpolate=True`. It uses MRC parameters scaled by 0.0001 and FC/WP water contents scaled by 0.01. Missing pixels can reduce interpolation coverage. For a reproducible example at 44.808, 20.440 and 15 cm, 30 ± 1% volumetric water content gives approximately −46.35 kPa with bounds −55.68 to −38.71 kPa. FC is −32.40 kPa and WP is −1071.08 kPa. These are model outputs, not direct pressure measurements.

The dashboard searches `soil-data/` at the project root, in `monitor/`, then in the working directory. Override with `python dashboard.py --port /dev/ttyACM0 --soil-dir /path/to/rasters`. Live mode never substitutes simulated soil. Keep the MRC, FC and WP GeoTIFFs for each tile together.

**History:** Close the dashboard before backing up `~/.config/sparklingz/`. The `network-*.sqlite3` files contain locations, settings and samples per channel fingerprint. Changing calibration, location or depth reinterprets existing readings for that ID. Back up before moving a probe. Keep these files private.

## 7. Build from source

Skip this section when using the prebuilt application. The desktop tools run directly in Python. Firmware compilation requires Internet access for PlatformIO packages, toolchains and libraries. The target must be explicitly set to `seeed-xiao-s3`.

```bash
source "$HOME/.venvs/sparklingz/bin/activate"
python -m pip install platformio==6.1.19
cd "$HOME/Sparklingz/sparklingz-sensor-node"
pio run -e seeed-xiao-s3 -t clean
pio run -e seeed-xiao-s3 -j4
ls -lh .pio/build/seeed-xiao-s3/firmware-*.bin
```

Choose the application ending in `.bin` and exclude `.factory.bin`. The following Bash commands require exactly one matching application and print its full path.

```bash
mapfile -t apps < <(find "$PWD/.pio/build/seeed-xiao-s3" -maxdepth 1 -name 'firmware-*.bin' ! -name '*.factory.bin')
if (( ${#apps[@]} == 1 )); then
    printf 'Sensor application: %s\n' "${apps[0]}"
    python -m esptool --chip esp32s3 image-info "${apps[0]}"
else
    echo "Expected exactly one application. Clean and rebuild before flashing."
fi
```

For a custom build, follow the device prerequisites in section 3B and substitute the printed absolute application path for `sparklingz-sensor.app.bin` in the write command. The supplied SHA256SUMS applies only to the bundled binary. Building does not update that binary automatically. Never write a factory image at the application offset.

For the separate custom gateway experiment, run the same PlatformIO build inside `sparklingz-master-node/`. Both roles use identical output naming. Keep the binaries separate. [Custom gateway commissioning](sparklingz-master-node/README.md) uses a different protocol. The stock dashboard receiver needs no custom build.

Run the automated checks without connected boards.

```bash
cd "$HOME/Sparklingz/monitor"
python -B -m unittest -v
python -B test_firmware.py
```

The tests cover pairing logic, radio settings, packet parsing, boot order, history, calibration and soil calculations. The native firmware simulation exercises sampling and reporting on a simulated clock. Confirm real reception with two boards after any firmware change.

## 8. Troubleshooting

| Symptom | Checks |
| --- | --- |
| No serial port, USB error −71 | Inspect `sudo dmesg -w` and `lsusb`. Try a known data cable and direct port. Test BOOT mode. If only the bare board enumerates, disconnect power and inspect B2B alignment, cable clearance and power. Linux must enumerate USB before Python can open a port. |
| Port opens but the board does not respond | Exit BOOT with a normal reset. Wait ten seconds and rediscover the port. Close competing serial clients. Verify which board is connected. |
| Region or preset stays at 0 | On the stock receiver run `python veza.py radio /dev/ttyACM0`, confirm with `DA`, wait for restart, then repeat `podesavanje` and `provera`. The radio-only command leaves the channel unchanged. |
| No packets after two minutes | Verify the master profile and key, sensor pairing, normal boot and both antennas. A receiver connected to the PC is required throughout live viewing. Reopen the viewer after USB disconnection. |
| Sensor log shows only AGC resets | These are radio maintenance messages. Check for `[SAMPLE]` and `[TX]` on the sensor at 115200 baud. A queued transmission does not prove reception. Check the receiver timestamp. |
| Only FC and WP appear | Ensure calibration and σ are saved. In the raw viewer check whether CAP falls between the two calibration counts. For example, an index of 0.00044 corresponds to about 2273 counts. Check wiring and saturation before changing calibration. |
| Missing soil thresholds | Check the detected directory, tile coverage, coordinate order and depth. Test the example location in section 6. |
| Very large negative pressure | Check the probe supply, dry-end calibration and ADC saturation. Pressure becomes unbounded near residual water content. Do not tune calibration merely to change the plot scale. |
| Missing temperatures | Check D6, common ground, DS18B20 supply and pull-up. Flag 4 means that the temperature sample is invalid. |
