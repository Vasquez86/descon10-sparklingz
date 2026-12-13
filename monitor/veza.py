"""Podesi namenski Meshtastic prijemnik ili prenesi njegov ključ preko USB-a."""
import argparse
import hashlib
import json
from pathlib import Path
import re
import secrets
import time

import serial
from meshtastic.mesh_interface import MeshInterface
from meshtastic.serial_interface import SerialInterface
from meshtastic.protobuf import config_pb2

NAME = "SZ-SENZOR-01"
CHANNEL = "Sparklingz"
CONFIG = Path.home() / ".config" / "sparklingz" / "monitor.json"
LORA = config_pb2.Config.LoRaConfig


def fingerprint(key):
    return hashlib.sha256(key).hexdigest()


def connect_master(port):
    for attempt in range(3):
        try:
            return SerialInterface(devPath=port, timeout=30)
        except (MeshInterface.MeshInterfaceError, OSError, TimeoutError):
            if attempt == 2:
                raise ValueError(f"Master ne odgovara na {port}. Proveri port, zatvori GUI i probaj ponovo.") from None
            print("Čekam da master završi restart…")
            time.sleep(4)


def radio_profile(node):
    if node.localConfig is None:
        raise ValueError("Nedostaje konfiguracija mastera. Proveri USB vezu.")
    radio = node.localConfig.lora
    return {
        "region": (radio.region, LORA.EU_868),
        "use_preset": (radio.use_preset, True),
        "modem_preset": (radio.modem_preset, LORA.MEDIUM_FAST),
        "channel_num": (radio.channel_num, 0),
        "override_frequency": (radio.override_frequency, 0),
        "frequency_offset": (radio.frequency_offset, 0),
    }


def profile(node):
    if not node.channels:
        raise ValueError("Master nije poslao podatke o kanalima. Proveri USB vezu.")
    ch = node.channels[0]
    return {
        **radio_profile(node),
        "uloga kanala 0": (ch.role, 1),
        "naziv kanala": (ch.settings.name, CHANNEL),
        "dužina ključa u bajtovima": (len(ch.settings.psk), 32),
        "ključ nije prazan": (any(ch.settings.psk), True),
    }


def validate(settings):
    diff = [f"{name} = {value!r} (očekivano {expected!r})"
            for name, (value, expected) in settings.items() if value != expected]
    if diff:
        raise ValueError("Master ima drugačije postavke\n" + "\n".join(diff))


def master_key(node):
    validate(profile(node))
    return bytes(node.channels[0].settings.psk)


def read_master(port, verbose=False, *, radio_only=False):
    radio = connect_master(port)
    try:
        if radio_only:
            settings = radio_profile(radio.localNode)
            for name, (value, _) in settings.items():
                print(f"{name} = {value!r}")
            validate(settings)
            return
        if verbose:
            for name, (value, _) in profile(radio.localNode).items():
                print(f"{name} = {value!r}")
        return master_key(radio.localNode)
    finally:
        radio.close()


def configure(node, *, radio_only=False):
    radio_profile(node)
    channel_changed = False
    if not radio_only:
        profile(node)
        ch = node.channels[0]
        if ch.role != 1:
            raise ValueError("Primarni kanal mora biti na indeksu 0.")
        original_channel = ch.SerializeToString()
        if ch.settings.name != CHANNEL or len(ch.settings.psk) != 32 or not any(ch.settings.psk):
            ch.settings.psk = secrets.token_bytes(32)
        ch.settings.name = CHANNEL
        ch.settings.uplink_enabled = False
        ch.settings.downlink_enabled = False
        channel_changed = ch.SerializeToString() != original_channel
    radio = node.localConfig.lora
    original_radio = radio.SerializeToString()
    radio.region = LORA.EU_868
    radio.use_preset = True
    radio.modem_preset = LORA.MEDIUM_FAST
    radio.channel_num = 0
    radio.override_frequency = 0
    radio.frequency_offset = 0
    radio.override_duty_cycle = False
    if channel_changed:
        print("Upisujem primarni kanal.")
        node.writeChannel(0)
        time.sleep(1)
    if radio.SerializeToString() != original_radio:
        if not channel_changed:
            print("Kanal i ključ ostaju isti. Upisujem samo LoRa podešavanja.")
            node.ensureSessionKey()
        # Send LoRa separately and last: this write can restart the master.
        print("LoRa upis EU_868 (3), MEDIUM_FAST (4)")
        node.writeConfig("lora")
    elif not channel_changed:
        print("Podešavanja već odgovaraju. Preskačem upis.")
    return None if radio_only else bytes(ch.settings.psk)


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
    parser.add_argument("action", choices=["podesavanje", "radio", "upari", "provera"])
    parser.add_argument("port", help="USB port običnog Meshtastic mastera")
    args = parser.parse_args()
    if args.action in ("podesavanje", "radio"):
        radio_only = args.action == "radio"
        what = "samo radio" if radio_only else "primarni kanal i radio"
        if input(f"Menjam {what} na EU_868 / MEDIUM_FAST. Upiši DA za nastavak > ") != "DA":
            return
        master = connect_master(args.port)
        try:
            expected = configure(master.localNode, radio_only=radio_only)
        finally:
            master.close()
        print("Čekam da master bude spreman i ponovo čitam postavke…")
        time.sleep(10)
        if radio_only:
            read_master(args.port, radio_only=True)
            print("Radio potvrđen. Pokreni podesavanje za kanal Sparklingz.")
            return
        if read_master(args.port) != expected:
            raise ValueError("Master je vratio drugi ključ. Uparivanje je zaustavljeno.")
        print("Postavke i ključ potvrđeni. Pokreni upari.")
        return
    key = read_master(args.port, verbose=args.action == "provera")
    if args.action == "provera":
        print("OK — master je spreman za uparivanje.")
        return
    port = input("Priključi samo senzor, sačekaj 10 s i unesi port [/dev/ttyACM0] > ").strip()
    with serial.Serial(port or "/dev/ttyACM0", 115200, timeout=.25,
                       write_timeout=2, exclusive=True) as dev:
        cfg = pair(dev, key)
    CONFIG.parent.mkdir(parents=True, exist_ok=True)
    CONFIG.write_text(json.dumps(cfg), encoding="utf-8")
    print("Upareno", cfg["name"], cfg["id"])
    print("Resetuj senzor. Za praćenje koristi drugi USB port, a za autonomni rad punjač. Vrati master na računar.")


if __name__ == "__main__":
    try:
        main()
    except (OSError, ValueError, MeshInterface.MeshInterfaceError) as exc:
        raise SystemExit(str(exc))
