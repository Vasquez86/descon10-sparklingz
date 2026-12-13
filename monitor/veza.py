"""Podesi namenski Meshtastic prijemnik ili prenesi njegov ključ preko USB-a."""
import argparse
import hashlib
import json
from pathlib import Path
import re
import secrets
import time

import serial
from meshtastic.serial_interface import SerialInterface
from meshtastic.protobuf import config_pb2

NAME = "SZ-SENZOR-01"
CHANNEL = "Sparklingz"
CONFIG = Path.home() / ".config" / "sparklingz" / "monitor.json"
LORA = config_pb2.Config.LoRaConfig


def fingerprint(key):
    return hashlib.sha256(key).hexdigest()


def master_key(node):
    radio = node.localConfig.lora
    ch = node.channels[0]
    if not (radio.region == LORA.EU_868 and radio.use_preset
            and radio.modem_preset == LORA.MEDIUM_FAST
            and not radio.channel_num and not radio.override_frequency
            and not radio.frequency_offset and ch.role == 1
            and ch.settings.name == CHANNEL and len(ch.settings.psk) == 32
            and any(ch.settings.psk)):
        raise ValueError("Master nema očekivani kanal ili LoRa profil. Pokreni podesavanje.")
    return bytes(ch.settings.psk)


def configure(node):
    ch = node.channels[0]
    if ch.role != 1:
        raise ValueError("Primarni kanal mora biti na indeksu 0.")
    radio = node.localConfig.lora
    radio.region = LORA.EU_868
    radio.use_preset = True
    radio.modem_preset = LORA.MEDIUM_FAST
    radio.channel_num = 0
    radio.override_frequency = 0
    radio.frequency_offset = 0
    radio.override_duty_cycle = False
    if ch.settings.name != CHANNEL or len(ch.settings.psk) != 32 or not any(ch.settings.psk):
        ch.settings.psk = secrets.token_bytes(32)
    ch.settings.name = CHANNEL
    ch.settings.uplink_enabled = False
    ch.settings.downlink_enabled = False
    node.beginSettingsTransaction()
    node.writeChannel(0)
    node.writeConfig("lora")
    node.commitSettingsTransaction()


def exchange(dev, command, pattern):
    for _ in range(3):
        dev.write(command + b"\n")
        end = time.monotonic() + 3
        while time.monotonic() < end:
            match = re.fullmatch(pattern, dev.readline().strip())
            if match:
                return match[1].decode()
    raise ValueError("Senzor ne odgovara. Proveri firmware, USB port i RESET.")


def pair(dev, key):
    dev.reset_input_buffer()
    number = int(exchange(dev, b"!STATUS", rb"@SZ (\d+) \d+ \d+ \d+"))
    expected = f"!{number:08x}"
    sender = exchange(dev, b"!MONITOR " + key.hex().encode(),
                      rb"@SZ MONITOR " + NAME.encode() + rb" (![0-9a-f]{8})")
    if sender != expected:
        raise ValueError("ID senzora se promenio tokom uparivanja.")
    return {"id": sender, "name": NAME, "channel": fingerprint(key)}


def main():
    parser = argparse.ArgumentParser()
    parser.add_argument("action", choices=["podesavanje", "upari"])
    parser.add_argument("port", help="USB port običnog Meshtastic mastera")
    args = parser.parse_args()
    if args.action == "podesavanje":
        if input("Menjam primarni kanal i radio na EU_868 / MEDIUM_FAST. Upiši DA za nastavak > ") != "DA":
            return
    with SerialInterface(devPath=args.port, timeout=20) as master:
        if args.action == "podesavanje":
            configure(master.localNode)
            print("Podešavanja poslata. Sačekaj restart, pa pokreni upari.")
            return
        key = master_key(master.localNode)
    port = input("Priključi samo senzor, sačekaj 5 s i unesi port [/dev/ttyACM0] > ").strip()
    with serial.Serial(port or "/dev/ttyACM0", 115200, timeout=.25,
                       write_timeout=2, exclusive=True) as dev:
        cfg = pair(dev, key)
    CONFIG.parent.mkdir(parents=True, exist_ok=True)
    CONFIG.write_text(json.dumps(cfg), encoding="utf-8")
    print("Upareno", cfg["name"], cfg["id"])
    print("Pokreni senzor na USB punjaču bez podataka. Vrati master na računar.")


if __name__ == "__main__":
    try:
        main()
    except (OSError, ValueError, TimeoutError) as exc:
        raise SystemExit(str(exc))
