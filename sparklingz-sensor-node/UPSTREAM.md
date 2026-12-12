# Meshtastic 2.7.23

https://github.com/meshtastic/firmware.git
Pinned commit `c0e52e6e1c2a5e5aaa960de853f5f9f917084ec5` (development snapshot, distinct from the release tag).

Exported independently from `Vasquez86/descon10-sparklingz` commit
`f29d70b0665c14e5844373c3643962e6951861ed`, subtree `meshtastic-firmware-master`.
Compared recursive Git tree entries including modes and object IDs. All entries match after excluding upstream-only submodule pointers meshtestic and protobufs, .vscode/extensions.json and release/.gitignore. Generated nanopb files are included.

## Baseline inspection

The seeed-xiao-s3 variant sets GPS RX/TX on 44/43, standby on 1 and I2C on 5/6. Do not connect the sensor harness to stock firmware. Preserve SX1262 SPI 7/8/9, select 41, reset 42, DIO1 39, busy 40, RX enable 38, DIO2 RF switch and DIO3 1.8 V TCXO.

src/main.cpp setup runs before module registration. Sampling-only wake must exit before peripheral initialization. SinglePortModule filters decoded port and allocDataPacket uses router allocation. Port 256 is PRIVATE_APP. The generated Data.payload capacity is 233 bytes. RadioLibInterface::send queues traffic. Only startSend reaches startTransmit, and completion is separate from queue admission.

## Changes relative to the imported tree

| Path | Reason |
|---|---|
| variants/esp32s3/seeed_xiao_s3/variant.h | Remove GPS, shared I2C, automatic battery, display, button and LED ownership. Exclude competing services. Preserve B2B radio definitions. |
| src/main.cpp | Run early role boot, dedicate USB CDC to Sparklingz, set runtime private channel after NodeDB initialization, register role and routing modules and tick with a bounded loop delay. |
| src/FSCommon.h | Disable automatic formatting after mount failure for this board. |
| src/mesh/RadioLibInterface.cpp | Gate actual TX after channel access by time, ID and rolling budget, report start and TX interrupt separately. |
| src/modules/AdminModule.cpp | Guard ESP OTA implementation with the same Wi-Fi condition as its include. The stock file otherwise fails when Wi-Fi is compiled out. |
| README.md and AGENTS.md | Build instructions and local invariants. |

The sensor alone extends variants/esp32s3/seeed_xiao_s3/platformio.ini with
OneWire 2.3.8. Added role and common code lives in src/modules/sparklingz.
The root platformio.ini remains upstream. Build the explicitly named environment.
The radio gates are scoped to SEEED_XIAO_S3. Do not use this fork as generic
firmware for other board targets.
