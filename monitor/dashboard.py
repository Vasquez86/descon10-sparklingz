"""Sparklingz network dashboard. Run with --demo or --port /dev/ttyACM0."""

import argparse
from concurrent.futures import ThreadPoolExecutor
from datetime import datetime
import json
import math
from queue import Queue
import threading
import time
import tkinter as tk
from tkinter import ttk, messagebox

from matplotlib.backends.backend_tkagg import FigureCanvasTkAgg
from matplotlib.dates import DateFormatter
from matplotlib.figure import Figure
from tkintermapview import TkinterMapView
from io import BytesIO
from PIL import Image, ImageTk
import requests

from gui import CONFIG, listen, table
from measurements import DemoSoil, History, Site, report, load_soil, references

INK = "#153c40"
GREEN = "#007863"
FIELDS = dict(
    lat="Širina °",
    lon="Dužina °",
    depth="Dubina (cm)",
    period="Period (s)",
    sigma="Greška σ (p.p.)",
    cap1="CAP 1",
    water1="Vlaga 1 (%)",
    cap2="CAP 2",
    water2="Vlaga 2 (%)",
)


def show(v):
    return "—" if v is None else f"{v:g}"


class SensorMap(TkinterMapView):
    # Only fetch visible OSM tiles. Create Tk objects exclusively on the UI thread.
    def pre_cache(self):
        pass

    def load_images_background(self):
        # The library worker holds CanvasTile references. Its __del__ calls Tk
        # even if the last reference is dropped on a worker during shutdown.
        pass

    def __init__(self, *args, **kwargs):
        self.jobs = {}
        self.pool = ThreadPoolExecutor(max_workers=3)
        super().__init__(*args, **kwargs)

    def destroy(self):
        self.pool.shutdown(wait=False, cancel_futures=True)
        super().destroy()

    @staticmethod
    def fetch(zoom, x, y):
        try:
            response = requests.get(
                f"https://tile.openstreetmap.org/{zoom}/{x}/{y}.png",
                headers={
                    "User-Agent": "Sparklingz/1.0 (+https://github.com/Vasquez86/descon10-sparklingz)"
                },
                timeout=6,
            )
            response.raise_for_status()
            return Image.open(BytesIO(response.content)).convert("RGB")
        except (OSError, requests.RequestException):
            return None

    def update_canvas_tile_images(self):
        while self.image_load_queue_tasks:
            key, tile = self.image_load_queue_tasks.pop()
            z, x, y = key
            if z != round(self.zoom) or tuple(tile.tile_name_position) != (x, y):
                continue
            if key not in self.jobs:
                self.jobs[key] = (self.pool.submit(SensorMap.fetch, *key), [])
            self.jobs[key][1].append(tile)
        for key, (job, tiles) in list(self.jobs.items()):
            if not job.done():
                continue
            del self.jobs[key]
            z, x, y = key
            raw = job.result()
            image = ImageTk.PhotoImage(raw) if raw else self.empty_tile_image
            if raw:
                self.tile_image_cache[f"{z}{x}{y}"] = image
            for tile in tiles:
                if z == round(self.zoom) and tuple(tile.tile_name_position) == (x, y):
                    tile.set_image(image)
        if self.running:
            self.after(40, self.update_canvas_tile_images)


class Dashboard:
    def __init__(self, root, history, soil, events):
        self.root, self.history, self.soil, self.events = root, history, soil, events
        self.node = None
        self.locations = None
        root.title("Sparklingz  /  Mreža senzora")
        root.geometry(
            f"{min(root.winfo_screenwidth(),1180)}x{min(root.winfo_screenheight()-40,790)}"
        )
        root.configure(bg=INK)
        self.status = tk.StringVar(value="Povezivanje…")
        tk.Label(
            root,
            text="SPARKLINGZ    /    Zemljište",
            font=("TkDefaultFont", 16, "bold"),
            fg="white",
            bg=INK,
        ).pack(side="top", anchor="w", padx=18, pady=(12, 0))
        tk.Label(root, textvariable=self.status, bg=INK, fg="#a6e9cd").pack(
            anchor="w", padx=18, pady=(2, 10)
        )
        body = ttk.Frame(root, padding=10)
        body.pack(fill="both", expand=True)
        bar = ttk.Frame(body)
        bar.pack(fill="x")
        ttk.Label(bar, text="Senzori", font=("TkDefaultFont", 13, "bold")).pack(
            side="left"
        )
        self.hours = tk.StringVar(value="1")
        for h in ("1", "6", "24"):
            ttk.Radiobutton(
                bar, text=h + " h", variable=self.hours, value=h, command=self.refresh
            ).pack(side="right")
        holder = ttk.Frame(body)
        holder.pack(fill="x")
        scroll = ttk.Scrollbar(holder)
        scroll.pack(side="right", fill="y")
        self.grid = table(
            holder,
            [
                "ID",
                "GPS",
                "Dubina (cm)",
                "Period (s)",
                "σ vlage (p.p.)",
                "Poslednji prijem",
            ],
            [120, 210, 110, 100, 130, 150],
            4,
        )
        scroll.configure(command=self.grid.yview)
        self.grid.configure(yscrollcommand=scroll.set)
        self.grid.bind("<<TreeviewSelect>>", self.select)
        pane = ttk.Panedwindow(body, orient="horizontal")
        pane.pack(fill="both", expand=True)
        left, right = ttk.Frame(pane), ttk.Frame(pane, padding=(12, 0, 0, 0))
        pane.add(left, weight=3)
        pane.add(right, weight=2)
        self.title = ttk.Label(left, font=("TkDefaultFont", 12, "bold"))
        self.title.pack(anchor="w")
        self.note = ttk.Label(left, wraplength=590, foreground=INK)
        self.note.pack(side="bottom", anchor="w")
        self.fig = Figure(figsize=(6, 4), layout="constrained")
        self.canvas = FigureCanvasTkAgg(self.fig, left)
        self.canvas.get_tk_widget().pack(fill="both", expand=True)
        ttk.Label(
            right,
            text="Prosek pritiska  ·  poslednjih 60 min",
            font=("TkDefaultFont", 11, "bold"),
        ).pack(anchor="w")
        form = ttk.Frame(right)
        form.pack(side="bottom", fill="x")
        self.entries = {}
        for i, (k, label) in enumerate(FIELDS.items()):
            col = i % 3
            form.columnconfigure(col, weight=1)
            ttk.Label(form, text=label).grid(
                row=i // 3 * 2, column=col, sticky="w", pady=(5, 0)
            )
            field = ttk.Entry(form, width=12)
            field.grid(row=i // 3 * 2 + 1, column=col, sticky="ew", padx=(0, 5))
            self.entries[k] = field
        ttk.Button(form, text="Sačuvaj postavke senzora", command=self.save).grid(
            row=6, columnspan=3, sticky="ew", pady=6
        )
        ttk.Label(form, text="Klik na mapu popunjava GPS izabranog senzora.").grid(
            row=7, columnspan=3, sticky="w"
        )
        ttk.Label(
            right, text="© OpenStreetMap contributors  ·  openstreetmap.org/copyright"
        ).pack(side="bottom")
        self.map = SensorMap(right, width=420, height=260, corner_radius=0)
        self.map.pack(fill="both", expand=True)
        self.map.set_position(44.8, 20.46)
        self.map.set_zoom(10)
        self.map.add_left_click_map_command(self.position)
        root.after(200, self.poll)

    def position(self, coords):
        for key, x in zip(("lat", "lon"), coords):
            self.entries[key].delete(0, "end")
            self.entries[key].insert(0, f"{x:.6f}")

    def select(self, event=None):
        sel = self.grid.selection()
        if not sel or self.node == sel[0]:
            return
        self.node = sel[0]
        site = self.history.sites()[self.node]
        for key, entry in self.entries.items():
            entry.delete(0, "end")
            v = getattr(site, key)
            if v is not None:
                entry.insert(0, str(v))
        self.refresh()

    def save(self):
        if not self.node:
            return
        try:
            data = {
                k: e.get().strip().replace(",", ".") for k, e in self.entries.items()
            }
            site = Site(
                **{
                    k: int(v) if k == "period" else float(v) if v else None
                    for k, v in data.items()
                }
            )
            self.history.save(self.node, site)
        except ValueError as exc:
            messagebox.showerror("Proveri unos", str(exc))
            return
        self.refresh()

    def poll(self):
        dirty = False
        while not self.events.empty():
            msg = self.events.get()
            if isinstance(msg, str):
                self.status.set(msg)
            else:
                self.history.add(*msg)
                self.status.set("USB povezan   •   Poslednji paket " + msg[0])
                dirty = True
        if dirty or time.time() >= getattr(self, "due", 0):
            self.refresh()
        self.root.after(500, self.poll)

    def refresh(self):
        now = int(time.time())
        self.due = now + 10
        sites = self.history.sites()
        pins = {}
        for node, s in sites.items():
            points, last, avg, reason = self.history.series(
                node,
                s,
                self.soil,
                now,
                int(self.hours.get()) if node == self.node else 1,
            )
            gps = "—"
            if s.lat is not None:
                gps = f"{s.lat:.6f}, {s.lon:.6f}"
                pins[node] = (s.lat, s.lon, avg)
            (t,) = self.history.db.execute(
                "SELECT MAX(t) FROM samples WHERE node=?", (node,)
            ).fetchone()
            row = (
                node,
                gps,
                show(s.depth),
                s.period,
                show(s.sigma),
                datetime.fromtimestamp(t).strftime("%d.%m. %H:%M:%S") if t else "—",
            )
            if self.grid.exists(node):
                self.grid.item(node, values=row)
            else:
                self.grid.insert("", "end", iid=node, values=row)
            if node == self.node:
                try:
                    limits = references(self.soil, s)
                except (ValueError, ArithmeticError, OSError, RuntimeError) as exc:
                    limits, reason = None, str(exc)
                self.plot(points, last, reason, limits)
        if sites and not self.node:
            self.grid.selection_set(next(iter(sites)))
        if not sites:
            self.title.config(text="Čekam prvi Sparklingz paket…")
        if getattr(self, "shown", None) == (pins, self.node):
            return
        self.shown = (pins, self.node)
        self.map.delete_all_marker()
        locs = [p[:2] for p in pins.values()]
        if locs and locs != self.locations:
            self.locations = locs
            y, x = zip(*locs)
            if len(set(locs)) == 1:
                self.map.set_position(*locs[0])
                self.map.set_zoom(15)
            else:
                self.map.fit_bounding_box((max(y), min(x)), (min(y), max(x)))
                self.map.set_zoom(max(1, self.map.zoom - 2))
        for node, (lat, lon, avg) in pins.items():
            label = "—" if avg is None else f"{avg:.1f} kPa"
            self.map.set_marker(
                lat,
                lon,
                text=f"{node}\n{label}",
                text_color=INK,
                marker_color_circle="white",
                marker_color_outside=GREEN if node == self.node else INK,
                command=lambda marker, n=node: self.grid.selection_set(n),
            )

    def plot(self, points, last, reason, limits):
        self.title.config(text=f"{self.node}    /    {len(points)} uzoraka")
        self.fig.clear()
        a, b = self.fig.subplots(2, sharex=True)
        dates = [datetime.fromtimestamp(t) for t, _, _ in points]
        a.plot(dates, [v for _, v, _ in points], ".-", color=GREEN, ms=3)
        a.set_title("Indeks vlage   ·   1/CAP", loc="left", fontsize=11)
        b.set_title("Matrični pritisak   ·   kPa", loc="left", fontsize=11)
        if last:

            def series(key):
                return [
                    (
                        getattr(r, key)
                        if r and math.isfinite(getattr(r, key))
                        else math.nan
                    )
                    for _, _, r in points
                ]

            b.fill_between(
                dates,
                series("pressure_low_kpa"),
                series("pressure_high_kpa"),
                alpha=0.2,
                color="#2072be",
                label="±1σ vlage",
            )
            b.plot(dates, series("pressure_kpa"), ".-", color="#2072be", ms=3)
            lo, hi = last.pressure_range_kpa
            reason = (
                f"Poslednji proračun   {last.pressure_kpa:.2f} kPa   [{lo:.2f}, {hi:.2f}]   •   θ {100*last.theta:.1f}%   "
                + " ".join(last.notes)
            )
        if limits:
            fc, wp = limits
            if math.isfinite(wp) and abs(wp) > 10 * max(abs(fc), 1):
                b.set_yscale("symlog", linthresh=10)
                b.yaxis.set_major_formatter("{x:g}")
                b.set_title(
                    "Matrični pritisak   ·   kPa   ·   simetrična log skala",
                    loc="left",
                    fontsize=11,
                )
            for label, y, c in [
                ("FC", limits[0], GREEN),
                ("WP", limits[1], "#be5839"),
            ]:
                if math.isfinite(y):
                    b.axhline(y, color=c, ls="--", label=f"{label} {y:.1f}")
            if b.get_legend_handles_labels()[0]:
                b.legend(fontsize=8, ncol=3)
        for ax in (a, b):
            ax.grid(alpha=0.18)
            ax.spines[["top", "right"]].set_visible(False)
            ax.tick_params(labelsize=8)
        b.xaxis.set_major_formatter(DateFormatter("%H:%M"))
        if len(dates) < 2:
            now = time.time()
            b.set_xlim(
                datetime.fromtimestamp(now - int(self.hours.get()) * 3600),
                datetime.fromtimestamp(now),
            )
        self.note.config(text=reason)
        self.canvas.draw_idle()


def main():
    parser = argparse.ArgumentParser()
    parser.add_argument("--port", default="/dev/ttyACM0")
    parser.add_argument("--soil-dir")
    parser.add_argument("--demo", action="store_true")
    args = parser.parse_args()
    events, stop = Queue(), threading.Event()
    try:
        soil = load_soil(args.soil_dir)
    except (OSError, ValueError, RuntimeError) as exc:
        parser.error(f"Greška učitavanja zemljišta — {exc}")
    if soil:
        print(f"EU-SoilHydroGrids • {soil.root}", flush=True)
    if args.demo:
        history = History(":memory:")
        if soil:
            events.put("DEMO   •   Simulirani uzorci   •   EU-SoilHydroGrids")
        else:
            soil = DemoSoil()
            events.put("DEMO   •   Simulirani uzorci i zemljište")
        for j, (lat, lon) in enumerate(
            [(44.808, 20.44), (44.79, 20.47), (44.812, 20.50)]
        ):
            node = f"!a014c00{j}"
            history.save(node, Site(lat, lon, 15 + j * 5, 10, 1, 3200, 10, 900, 45))
            for i in range(360):
                history.add(
                    node,
                    i,
                    int(time.time()) - 10 * i,
                    [(1350 + 120 * j + 110 * math.sin(i / 48 + j), 0, 0, 44)],
                )
    else:
        if not CONFIG.exists():
            raise SystemExit("Prvo pokreni python veza.py upari " + args.port)
        cfg = json.loads(CONFIG.read_text())
        history = History(CONFIG.with_name("network-" + cfg["channel"] + ".sqlite3"))
        if cfg["id"] not in history.sites():
            history.save(cfg["id"], Site())
        threading.Thread(
            target=listen, args=(args.port, cfg, events, stop, report), daemon=True
        ).start()
    root = tk.Tk()
    Dashboard(root, history, soil, events)
    try:
        root.mainloop()
    finally:
        stop.set()
        history.db.close()


if __name__ == "__main__":
    main()
