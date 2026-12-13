# Meshtastic stable reference

`stable/` is pinned to upstream tag `v2.7.26.54e0d8d`, commit
`54e0d8d0ab2ff56b3a9ce967e53f79e49af560fb`.

Initialize the independent reference checkout:

```bash
git submodule update --init stable
```

Provenance is in `stable-reference.json`. Verify the reference and compare
local source snapshots without publishing their contents:

```bash
python3 tools/compare-stable.py
python3 tools/compare-stable.py --json
```

For XIAO ESP32-S3, build `seeed-xiao-s3`. The `seeed_wio_tracker_L1`
environment targets nRF52840 and does not describe this hardware.

The Sparklingz role projects also provide an opt-in `seeed-xiao-s3-usb0-test`
environment. It selects the stock TinyUSB CDC transport while retaining the
existing application protocol, radio pins and original default build target.
The sensor checks the selected USB controller for service-mode detection.
Build it from the chosen role project:

```bash
PLATFORMIO_SETTING_ENABLE_TELEMETRY=no pio run -e seeed-xiao-s3-usb0-test
```

These diagnostic images require a physical USB test before treating the
controller choice as the confirmed root cause. They retain the existing
service-mode behavior and duty-cycle limits.
