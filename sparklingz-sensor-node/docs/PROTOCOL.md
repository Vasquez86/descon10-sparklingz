# Sparklingz protocol 1

These two builds use the same definitions in src/modules/sparklingz/common. Use
tools/check-pair.sh to compare them recursively. All integers below are unsigned
little endian unless marked signed. B, W, U and Q mean 1, 2, 4 and 8 bytes.
No C++ padding is transmitted. Each frame begins with version B = 1 and type B.
The last 16 bytes are the first 16 bytes of HMAC-SHA256 over sender U, intended
recipient U and the entire preceding frame including version/type. Use a unique
32-byte key per sensor, independent of the 32-byte private channel key. For a
physical broadcast, recipient is the individual sensor ID. Each broadcast
fragment is independently authenticated for one sensor and one packet.
No receiver infers confirmation from a missing fragment. A sensor knowing
only its own key cannot authorize deletion at another sensor.

The channel is Sparklingz, PRIVATE_APP 256, one hop, no transport ACK requested.
Generated meshtastic_Data_payload_t holds 233 bytes. Router.cpp checks encoded
size including the 16-byte mesh header against 255 and allows 12 extra bytes
for PKC when applicable. The port and length-delimited payload cost six protobuf
bytes at maximum size. The application caps frames including tag at 200, leaving
21 bytes even with PKC. With a 19-byte header, floor((200-19-16)/18) = 9.
Changing optional protobuf fields requires checking the encoded bound again.

## Bodies and total wire lengths

* 1 JOIN_REQUEST (42 bytes) hardware Q, node U, firmware U, capabilities B,
  RTC capacity W, battery B, transaction U.
* 2 JOIN_ACCEPT (67) node U, transaction U, config (41). The sender is the
  master. Join requires a matching outstanding transaction and authorized peer.
* 3 SENSOR_DATA (35 + 18n, 1 to 9 samples) generation U, original packet U,
  original batch U, zero-based batch index W, batch packet count W, n B,
  then n samples. Sample fields are ID U, UTC U, capacitive ADC W, resistive
  ADC W, signed temperature W in hundredths Celsius, mV W, percent B, flags B.
  Bits 0–3 mark invalid capacitive, resistive, temperature and battery readings.
  Bit 4 means low battery, bit 5 unsynchronized (timestamp 0). Bits 6–7 must be 0.
* 4 REPORT_END (28) report U, reporting generation U, planned count W.
* 5 ACK_CONFIG and 6 BROADCAST_ACK_CONFIG (43 plus optional sections) mask B,
  identity (20), reporting generation U. Bit 0 adds status B and receipt bitmap B.
  Bit 1 adds config. Bit 2 adds UTC U. In the single-packet fragment profile
  only status 0 and bitmap 1 confirm the identity. Status 2 means none.
  Partial delivery is represented by separately confirmed and missing fragments,
  not a cumulative ACK. A configuration or time update alone never deletes data.
* 7 LOW_BATTERY_ALERT, 8 CONFIG_REQUEST, 11 STATUS and 12 CONFIG_APPLIED
  (37 each) reporting generation U, report U, applied version U, missed count U,
  mV W and percent B. One detail frame is offered per report after manifest.
* 9 TIME_SYNC (30) reporting generation U, report U and UTC U.
* 10 REPORT_MANIFEST (50) identity, reporting generation U, fragment index W,
  fragment count W, new count W, backlog count W. Each fragment names one packet.
  Maximum 28 fragments. A lost manifest entry prevents ACK of that packet.
  Reports without END cannot be marked complete. An incomplete manifest still
  allows explicit receipt of entries that did arrive.

Identity is node, original generation, report, original batch, packet (five U).
Config is version, sampling epoch, sample interval, reporting epoch, report
interval, offset, slot duration, ACK window and UTC (nine U), low percent B,
critical mV W and duty permille W. Time fields are seconds. RTC retains the report
counter. Master saves generation and report high water marks on first manifest.
The next scheduled attempt reuses packet bytes and IDs, allocates a new mesh
packet and wraps the same identity in a new report. No public-channel fallback.
The protocol is specific to this pair. There is no interoperability claim for
other PRIVATE_APP users.

## Golden vector

Test key 01 followed by 31 zero bytes, sender 7, recipient 8. Generation 1,
packet 2, batch 3, index 0/1. Sample (4,5,6,7,-550,3700,52,0). Never use the
test key on a radio.

    01030100000002000000030000000000010001040000000500000006000700dafd740e3400559eb5bff8259e2119d3acc30be22193

Expired prefixes in Flash are omitted. The low 28 bits of a packet ID are its
original counter and the high nibble is the expired prefix length, 0 through 8.
The sample IDs remain unchanged. Local per-sample monotonic timestamps are
never included on the wire.
