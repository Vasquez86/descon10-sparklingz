# 44. Mandatory acceptance tests

| ID | Test | Expected result |
|---|---|---|
| T01 | Original directory integrity | No changes |
| T02 | Independent firmware builds | Both compile |
| T03 | Capacitive ADC | Valid filtered reading |
| T04 | DIY resistive sensor | Valid ADC reading, excitation disabled afterward |
| T05 | DS18B20 | Valid temperature and CRC handling |
| T06 | Battery ADC | Calibrated voltage reading |
| T07 | Sensor power shutdown | Sensors unpowered during sleep |
| T08 | Sampling-only boot | No LoRa RX/TX or unnecessary radio initialization |
| T09 | RTC persistence | Samples survive multiple deep sleeps |
| T10 | Successful report | RTC data cleared, zero sensor data Flash writes |
| T11 | Partial ACK | Only missing attempted packets written to Flash |
| T12 | ACK timeout | All attempted unconfirmed packets written to Flash |
| T13 | Backlog retransmission | Old eligible packets retransmitted |
| T14 | Duplicate packet | No duplicate master samples |
| T15 | Retention | Data older than 24 h is not retransmitted |
| T16 | Broadcast ACK | Only explicitly confirmed data removed |
| T17 | Broadcast omission | Sensor retains unconfirmed data |
| T18 | Configuration update | Valid config applied and persisted |
| T19 | Duty cycle persistence | Airtime survives deep sleep |
| T20 | Duty cycle exhaustion | No illegal transmission |
| T21 | Low battery | Forced report triggered once per threshold crossing |
| T22 | New sensor registration | Valid configuration received |
| T23 | Master unavailable | Sampling continues, failed deliveries retained |
| T24 | Invalid ACK | No unrelated data deleted |
| T25 | Interrupted Flash write | Safe recovery |
| T26 | Unsent RTC data | Remains in RTC, never spilled to Flash |
| T27 | Host disconnect | Master preserves acknowledged data |
| T28 | Time synchronization | Nodes follow common epochs |
| T29 | Buffer full | Forced report or bounded sampling suspension |
| T30 | GPIO ownership | No competing subsystem initialization |
| T31 | Radio shutdown | SX1262 remains asleep during sampling cycles |
| T32 | Parasitic powering | No sensor powering through signal lines |
| T33 | Authentication failure | Control message rejected |
| T34 | Multi-node reports | Scheduled slots and valid ACK behavior |
| T35 | Common protocol | Identical wire-format golden test vectors |
| T36 | Cold boot | Valid generation ID and safe airtime recovery |

Dodatno testirati:

- Truncated packets.
- Malformed sample counts.
- Unsupported protocol versions.
- Duplicate ACKs.
- Old generation ACKs.
- Replay attacks.
- Interrupted configuration writes.
- RTC corruption.
- Clock corrections.
- Report manifest loss.
- REPORT_END loss.
- Individual sensor failures.
- ADC saturation.
- Flash full.
- Master journal full.


These are acceptance criteria. Passing status requires explicit evidence in the build and test record.

## Evidence for v1.3

* Implemented and compiled on ESP32-S3 with PlatformIO 6.1.19, espressif32
  6.13.0. T01 compared original SHA256 hashes. T02 ran both baseline and
  modified builds. T35 compares shared sources and a fixed signed vector.
* bash tools/test-native.sh checks framing, all truncations, per-byte
  corruption, address binding, counts, negative temperature, config bounds,
  clock alignment, duty boundary and reset guard, CRC corruption, battery
  latch, saturation and retention policy. The sensor also substitutes GPIO,
  ADC and OneWire inputs to exercise T03–07 and release of excitation and
  supply. Battery calibration requires a physical voltage reference.
* python3 tools/test-pair.py runs the C++ receive handlers, collection, storage
  and settlement functions with mock persistence and radio calls. It covers
  partial delivery, unattempted packets, full disk, interrupted rename, replay,
  missing manifest, duplicate packets, mixed expiry, application ACK, exported
  receipts, join and configuration parsing. The harness extracts production
  functions by name, replacing time, NVS, send and apply functions. It does
  not exercise the actual scheduler, transport or Arduino boot sequence.
* Hardware verified — none. Test each row above before deployment. For T08,
  T09, T19, T30–32 measure SPI, reset, NSS, GPIO44 and current over at least
  two sampling wakes and one report. For T10–T18 and T23–27 remove RF and USB
  separately, interrupt power around commit and inspect pending IDs after boot.
  For T20–22 and T28–36 use at least two sensors, controlled battery supply,
  trusted UTC, RF capture and a one-hour rolling airtime audit. Verify USB
  CDC framing and clock drift. Do not transmit until authorized locally.

## Phase record

0–2 completed independently. Phase 3 built on both targets. Phases 4–18
were integrated in groups with incremental rebuilds and host tests, not a
separate two-board build after every phase. Phase 19 is partial. No claim of
hardware acceptance or testing the complete stock Meshtastic suite.
Outstanding work includes on-device NVS and interrupted-power testing, RF
collision and ACK timing, cold boot pin levels, time drift, long-running
storage exhaustion, and energy profiling. The master uses a dedicated USB
text extension rather than simultaneous stock phone API access. Status
messages are per-packet fragments. The service reset clears provisioning,
not all local state. Structured event logging is limited to USB diagnostics.

The final sensor linker map assigns 0x15b0 (5552 bytes) to sz::memory at
0x50000008 in .rtc_noinit. Sensor application uses 887341 bytes of Flash
and 78612 bytes of RAM per PlatformIO. Master uses 873797 bytes and 93380
bytes. The images are different. The upstream Git metadata query prints a
diagnostic in these exported trees and falls back to version 2.7.23.
See UPSTREAM.md for the pinned source. Use SHA256SUMS for artifact identity.
