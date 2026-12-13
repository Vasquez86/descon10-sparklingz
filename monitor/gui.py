"""Pregled poslednjih 500 poruka sa jednog uparenog senzora."""
import argparse
from datetime import datetime
import json
from queue import Queue
import re
import threading
import tkinter as tk
from tkinter import ttk

from pubsub import pub
from veza import CONFIG, NAME, SerialInterface, master_key, fingerprint


def decode(packet, cfg):
    if packet.get("channel", 0) != 0 or packet.get("from") != int(cfg["id"][1:], 16):
        return
    text = packet.get("decoded", {}).get("text", "")
    if not isinstance(text, str) or len(text) > 200:
        return
    parts = text.split()
    if not (3 <= len(parts) <= 8 and parts[0] == cfg["name"]
            and re.fullmatch(r"#[0-9]{1,10}", parts[1])):
        return
    rows = []
    for field in parts[2:]:
        if not re.fullmatch(r"\d+,\d+,-?\d+,\d+", field):
            return
        cap, res, temp, flags = map(int, field.split(","))
        if cap > 4095 or res > 4095 or not -32768 <= temp <= 32767 or flags > 255:
            return
        rows.append(("—" if flags & 1 else cap, "—" if flags & 2 else res,
                     "—" if flags & 4 else f"{temp / 100:.2f}", flags))
    return (datetime.now().strftime("%H:%M:%S"), parts[1], len(rows),
            packet.get("rxRssi", "—"), packet.get("rxSnr", "—"), text), rows


def listen(port, cfg, events, stop):
    def receive(packet, interface):
        if interface is master:
            message = decode(packet, cfg)
            if message:
                events.put(message)

    def lost(interface):
        if interface is master:
            events.put("USB veza prekinuta. Priključi master i ponovo pokreni pregled.")
            stop.set()

    try:
        with SerialInterface(devPath=port, timeout=20) as master:
            if fingerprint(master_key(master.localNode)) != cfg["channel"]:
                raise ValueError("Promenjen ključ kanala. Ponovi uparivanje.")
            pub.subscribe(receive, "meshtastic.receive.text")
            pub.subscribe(lost, "meshtastic.connection.lost")
            events.put(f"Povezan • {port} • Čekam poruke")
            stop.wait()
    except (Exception, SystemExit) as exc:
        events.put(f"Veza nije dostupna • {exc}")


def table(parent, labels, widths, height):
    widget = ttk.Treeview(parent, columns=labels, show="headings", height=height,
                          selectmode="browse")
    for label, width in zip(labels, widths):
        widget.heading(label, text=label)
        widget.column(label, width=width, stretch=width >= 100, anchor="w")
    widget.pack(fill="both", expand=True, pady=6)
    return widget


def main():
    parser = argparse.ArgumentParser()
    parser.add_argument("--port", default="/dev/ttyACM0")
    parser.add_argument("--demo", action="store_true")
    args = parser.parse_args()
    if args.demo:
        cfg = {"name": NAME, "id": "!12345678"}
    elif CONFIG.is_file():
        cfg = json.loads(CONFIG.read_text())
    else:
        raise SystemExit("Prvo pokreni python veza.py upari /dev/ttyACM0")
    root = tk.Tk()
    root.title("Sparklingz • Meshtastic")
    root.geometry("1020x580")
    frame = ttk.Frame(root, padding=18)
    frame.pack(fill="both", expand=True)
    ttk.Label(frame, text=f'{cfg["name"]}    {cfg["id"]}', font=("Sans", 17, "bold")).pack(anchor="w")
    status = tk.StringVar(value="Povezujem se…")
    ttk.Label(frame, textvariable=status).pack(anchor="w", pady=6)
    messages = table(frame, ("Prijem", "Izveštaj", "Uzorci", "dBm", "SNR", "Poruka"),
                     (80, 85, 65, 60, 60, 600), 9)
    ttk.Label(frame, text="Uzorci od najstarijeg do najnovijeg   •   — znači nedostupno").pack(anchor="w")
    scroll = ttk.Scrollbar(frame, orient="horizontal", command=messages.xview)
    scroll.pack(after=messages, fill="x")
    messages.configure(xscrollcommand=scroll.set)
    samples = table(frame, ("Redni broj", "Kapacitivni ADC", "Otporni ADC", "Temperatura °C", "Zastavice"),
                    (120, 180, 180, 180, 120), 6)
    history = {}
    events, stop = Queue(), threading.Event()

    def select(event):
        for item in messages.selection():
            samples.delete(*samples.get_children())
            for index, row in enumerate(history[item], 1):
                samples.insert("", "end", values=(index, *row))

    messages.bind("<<TreeviewSelect>>", select)

    def refresh():
        while not events.empty():
            event = events.get_nowait()
            if isinstance(event, str):
                status.set(event)
                continue
            values, rows = event
            item = messages.insert("", 0, values=values)
            history[item] = rows
            messages.selection_set(item)
            messages.see(item)
            if len(history) > 500:
                old = next(iter(history))
                messages.delete(old)
                del history[old]
            if not args.demo:
                status.set(f"Povezan • Poslednji prijem u {values[0]} • {args.port}")
        root.after(150, refresh)

    if args.demo:
        events.put("DEMO • simulirani prijem bez radija")
        events.put(decode({"from": 0x12345678, "rxRssi": -74, "rxSnr": 8,
                           "decoded": {"text": NAME + " #1" + " 2020,1350,2315,40" * 6}}, cfg))
    else:
        threading.Thread(target=listen, args=(args.port, cfg, events, stop), daemon=True).start()
    refresh()
    root.mainloop()
    stop.set()


if __name__ == "__main__":
    main()
