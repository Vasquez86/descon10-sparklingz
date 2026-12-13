import argparse
import re
import time

import serial
from serial.tools.list_ports import comports

parser = argparse.ArgumentParser(description="Provera Sparklingz USB veze")
parser.add_argument("uloga", choices=["master", "sensor"])
parser.add_argument("--port")
args = parser.parse_args()
cmd, pattern = {
    "master": (b"!GET_PROTOCOL_VERSION\n", rb"@SZ VERSION 1"),
    "sensor": (b"!STATUS\n", rb"@SZ \d+ \d+ \d+ \d+"),
}[args.uloga]
port = args.port
if not port:
    ports = [p.device for p in comports() if (p.vid, p.pid) in {(0x2886, 0x0059), (0x303A, 0x1001)}]
    if len(ports) != 1:
        parser.error(f"Priključi samo jednu ploču ili zadaj --port. Nađeni portovi {ports}")
    port = ports[0]
try:
    with serial.Serial(port, 115200, timeout=0.25, write_timeout=1, exclusive=True) as dev:
        dev.reset_input_buffer()
        for _ in range(12):
            dev.write(cmd)
            end = time.monotonic() + 1
            while time.monotonic() < end:
                line = dev.readline().strip()
                if re.fullmatch(pattern, line):
                    print("OK", args.uloga, port, line.decode())
                    raise SystemExit(0)
except serial.SerialException as exc:
    raise SystemExit(f"Greška na {port} — {exc}")
raise SystemExit(f"{port} postoji, ali {args.uloga} ne odgovara. Pritisni RESET bez BOOT i ponovi.")
