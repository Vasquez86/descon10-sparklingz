#!/usr/bin/env python3
"""Verify the pinned reference and compare tracked Sparklingz sources with it."""

import argparse
import configparser
import hashlib
import json
import re
import stat
import subprocess
from pathlib import Path

ROOT = Path(__file__).resolve().parents[1]
PROJECTS = {
    "initial": "meshtastic-firmware-master",
    "master": "sparklingz-master-node",
    "sensor": "sparklingz-sensor-node",
}
PINS = {
    "LORA_SCK": 7,
    "LORA_MISO": 8,
    "LORA_MOSI": 9,
    "SX126X_CS": 41,
    "SX126X_RESET": 42,
    "SX126X_DIO1": 39,
    "SX126X_BUSY": 40,
    "SX126X_RXEN": 38,
}


def digest(path):
    data = str(path.readlink()).encode() if path.is_symlink() else path.read_bytes()
    return hashlib.sha256(data).hexdigest()


def tracked_snapshot(folder):
    names = (
        subprocess.check_output(["git", "ls-files", "-z", "--", folder], cwd=ROOT)
        .decode()
        .split("\0")
    )
    return {
        str(Path(name).relative_to(folder)): digest(ROOT / name)
        for name in names
        if name
    }


def read_config(path):
    config = configparser.ConfigParser(interpolation=None)
    config.read(path)
    return config


def hardware(folder):
    variant = folder / "variants/esp32s3/seeed_xiao_s3"
    defines = dict(
        re.findall(
            r"^#define[ \t]+(\w+)[ \t]+([^\n/]+)",
            (variant / "variant.h").read_text(),
            re.MULTILINE,
        )
    )

    def resolve(name):
        seen = set()
        while not re.fullmatch(r"\d+", name):
            if name in seen:
                raise ValueError(f"Circular pin definition in {folder}: {name}")
            seen.add(name)
            name = defines[name].strip()
        return int(name)

    board = json.loads((folder / "boards/seeed-xiao-s3.json").read_text())
    env = read_config(variant / "platformio.ini")["env:seeed-xiao-s3"]
    mode = re.findall(r"-DARDUINO_USB_MODE=(\d+)", env["build_flags"])
    cdc = "-DARDUINO_USB_CDC_ON_BOOT=1" in board["build"]["extra_flags"]
    return {
        "version": dict(read_config(folder / "version.properties")["VERSION"]),
        "environment": "seeed-xiao-s3",
        "mcu": board["build"]["mcu"],
        "hw_model": env.getint("custom_meshtastic_hw_model"),
        "architecture": env["custom_meshtastic_architecture"],
        "pins": {name: resolve(name) for name in PINS},
        "usb_mode": int(mode[-1]),
        "usb_cdc_on_boot": cdc,
        "tcxo_voltage": float(defines["SX126X_DIO3_TCXO_VOLTAGE"]),
        "dio2_as_rf_switch": "#define SX126X_DIO2_AS_RF_SWITCH"
        in (variant / "variant.h").read_text(),
    }


def compare(reference, current):
    shared = reference.keys() & current.keys()
    changed = sorted(p for p in shared if reference[p] != current[p])
    return {
        "identical": len(shared) - len(changed),
        "changed": changed,
        "reference_only": sorted(reference.keys() - current.keys()),
        "project_only": sorted(current.keys() - reference.keys()),
    }


def inspect():
    metadata = json.loads((ROOT / "stable-reference.json").read_text())
    checkout = subprocess.check_output(
        ["git", "rev-parse", "HEAD"], cwd=ROOT / "stable", text=True
    ).strip()
    if checkout != metadata["commit"]:
        raise ValueError(f"Stable checkout is not the pinned release: {checkout}")
    reference = {}
    for line in (ROOT / metadata["checksum_manifest"]).read_text().splitlines():
        expected, name = line.split("  ", 1)
        path = ROOT / name
        if path.is_symlink() or digest(path) != expected:
            raise ValueError(f"Modified or damaged stable reference: {name}")
        relative = str(Path(name).relative_to("stable"))
        expected_mode = metadata["non_default_file_modes"].get(relative, "100644")
        if bool(path.stat().st_mode & stat.S_IXUSR) != (expected_mode == "100755"):
            raise ValueError(f"Changed executable mode: {name}")
        reference[relative] = expected
    for relative, target in metadata["symbolic_links"].items():
        path = ROOT / "stable" / relative
        if not path.is_symlink() or str(path.readlink()) != target:
            raise ValueError(f"Modified stable symbolic link: {relative}")
        reference[relative] = digest(path)
    if len(reference) != metadata["tracked_blob_count"]:
        raise ValueError("Stable manifest file count does not match metadata")

    report = {
        "upstream_tag": metadata["tag"],
        "upstream_commit": metadata["commit"],
        "stable_files_verified": len(reference),
        "hardware": {"stable": hardware(ROOT / "stable")},
        "comparison": {},
    }
    for role, folder in PROJECTS.items():
        report["hardware"][role] = hardware(ROOT / folder)
        report["comparison"][role] = compare(reference, tracked_snapshot(folder))
    for role, info in report["hardware"].items():
        if (
            info["mcu"] != "esp32s3"
            or info["hw_model"] != 81
            or info["architecture"] != "esp32-s3"
            or info["pins"] != PINS
            or not info["usb_cdc_on_boot"]
            or info["tcxo_voltage"] != 1.8
            or not info["dio2_as_rf_switch"]
        ):
            raise ValueError(f"Unexpected hardware configuration: {role}")
    master = ROOT / PROJECTS["master"] / "src/modules/sparklingz/common"
    sensor = ROOT / PROJECTS["sensor"] / "src/modules/sparklingz/common"
    common = sorted(p.relative_to(master) for p in master.rglob("*") if p.is_file())
    sensor_files = sorted(
        p.relative_to(sensor) for p in sensor.rglob("*") if p.is_file()
    )
    if common != sensor_files or any(
        digest(master / p) != digest(sensor / p) for p in common
    ):
        raise ValueError("Master and sensor common code differs")
    report["identical_common_files"] = [str(p) for p in common]
    return report


def main():
    parser = argparse.ArgumentParser(description=__doc__)
    parser.add_argument(
        "--json", action="store_true", help="Print the detailed comparison"
    )
    args = parser.parse_args()
    result = inspect()
    if args.json:
        print(json.dumps(result, indent=2))
        return
    print(
        f"PASS {result['stable_files_verified']} pristine files: {result['upstream_tag']}"
    )
    print("PASS XIAO ESP32-S3 hardware, B2B LoRa pins, TCXO and RF switch")
    print("PASS master/sensor common protocol sources are identical")
    for role, comparison in result["comparison"].items():
        info = result["hardware"][role]
        version = ".".join(
            info["version"][part] for part in ("major", "minor", "build")
        )
        print(
            f"{role}: {version}; USB mode {info['usb_mode']}; "
            f"{comparison['identical']} identical, {len(comparison['changed'])} changed, "
            f"{len(comparison['reference_only'])} reference-only, "
            f"{len(comparison['project_only'])} project-only files"
        )


if __name__ == "__main__":
    main()
