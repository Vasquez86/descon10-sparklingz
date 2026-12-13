"""Local history for the Sparklingz text protocol."""

from dataclasses import dataclass, asdict
from functools import lru_cache
import json
import math
import sqlite3
from pathlib import Path
import time

from gui import decode
from veza import NAME
from soil_hydraulics import SoilHydraulics, theta_to_pressure_kpa


def report(packet, cfg):
    sender = packet.get("from")
    if not isinstance(sender, int) or not 0 < sender < 0xFFFFFFFF:
        return
    node = f"!{sender:08x}"
    result = decode(packet, {"id": node, "name": NAME})
    if result:
        now = int(time.time())
        rx = packet.get("rxTime", 0)
        if not isinstance(rx, int) or not 1609459200 < rx <= now:
            rx = now
        return node, packet.get("id"), rx, result[1]


@dataclass
class Site:
    lat: float = None
    lon: float = None
    depth: float = None
    period: int = 10
    sigma: float = None
    cap1: float = None
    water1: float = None
    cap2: float = None
    water2: float = None

    def validate(self):
        for value, lo, hi in [
            (self.lat, -85, 85),
            (self.lon, -180, 180),
            (self.depth, 0, 200),
            (self.period, 1, 86400),
            (self.sigma, 0, 100),
            (self.cap1, 1, 4095),
            (self.cap2, 1, 4095),
            (self.water1, 0, 100),
            (self.water2, 0, 100),
        ]:
            if value is not None and not lo <= value <= hi:
                raise ValueError(f"{value} je van opsega {lo} … {hi}")
        if (self.lat is None) != (self.lon is None):
            raise ValueError("Unesi obe koordinate.")
        cal = (self.cap1, self.water1, self.cap2, self.water2)
        if any(x is not None for x in cal):
            if None in cal or self.cap1 == self.cap2 or self.water1 == self.water2:
                raise ValueError("Potrebne su dve različite kalibracione tačke.")

    def theta(self, cap):
        if (
            not self.cap1
            or not cap
            or not min(self.cap1, self.cap2) <= cap <= max(self.cap1, self.cap2)
        ):
            return None
        f = (1 / cap - 1 / self.cap1) / (1 / self.cap2 - 1 / self.cap1)
        return (self.water1 + f * (self.water2 - self.water1)) / 100


class Grids(SoilHydraulics):
    @lru_cache(maxsize=128)
    def parameters(self, lat, lon, depth):
        return super().get_parameters(lat, lon, depth, interpolate=True)

    def get_parameters(self, lat, lon, depth_cm, interpolate=True):
        p, info = self.parameters(lat, lon, depth_cm)
        # matric_pressure pops and extends the list of notes.
        return p, dict(info, notes=list(info["notes"]))


def load_soil(directory=None, monitor=Path(__file__).resolve().parent):
    if directory:
        return Grids(Path(directory).expanduser())
    for base in (monitor.parent, monitor, Path.cwd()):
        folder = base / "soil-data"
        if folder.is_dir() and any(folder.rglob("MRC_M_sl1_EU_*.tif")):
            return Grids(folder)
    return None


def references(soil, site):
    if soil is None or site.lat is None or site.depth is None:
        return None
    p, _ = soil.get_parameters(site.lat, site.lon, site.depth, interpolate=True)
    return tuple(theta_to_pressure_kpa(p[k], p) for k in ("fc", "wp"))


class DemoSoil(SoilHydraulics):
    def __init__(self):
        pass

    def get_parameters(self, lat, lon, depth_cm, interpolate=True):
        return dict(
            theta_r=0.05, theta_s=0.48, alpha=0.01, n=1.5, m=1 / 3, fc=0.32, wp=0.13
        ), {"notes": []}


class History:
    def __init__(self, path):
        self.db = sqlite3.connect(path)
        self.db.executescript("""
        CREATE TABLE IF NOT EXISTS sites(node TEXT PRIMARY KEY, settings TEXT);
        CREATE TABLE IF NOT EXISTS samples(node TEXT, packet INTEGER, t INTEGER,
            cap INTEGER, res INTEGER, temp REAL, flags INTEGER, UNIQUE(node,packet,t));
        CREATE INDEX IF NOT EXISTS by_time ON samples(node,t);
        """)

    def sites(self):
        return {
            node: Site(**json.loads(data))
            for node, data in self.db.execute("SELECT * FROM sites ORDER BY node")
        }

    def save(self, node, site):
        site.validate()
        with self.db:
            self.db.execute(
                "INSERT OR REPLACE INTO sites VALUES (?,?)",
                (node, json.dumps(asdict(site))),
            )

    def add(self, node, packet, rx, rows):
        sites = self.sites()
        if node not in sites:
            self.save(node, Site())
        period = sites.get(node, Site()).period
        with self.db:
            if self.db.execute(
                "SELECT 1 FROM samples WHERE node=? AND packet=? LIMIT 1",
                (node, packet),
            ).fetchone():
                return
            for i, (cap, res, temp, flags) in enumerate(reversed(rows)):
                self.db.execute(
                    "INSERT INTO samples VALUES (?,?,?,?,?,?,?)",
                    (
                        node,
                        packet,
                        rx - i * period,
                        None if flags & 1 else cap,
                        None if flags & 2 else res,
                        None if flags & 4 else float(temp),
                        flags,
                    ),
                )

    def series(self, node, site, soil, now, hours=1):
        points, values, last = [], [], None
        reason = ""
        if site.lat is None or site.depth is None:
            reason = "Unesi GPS i dubinu."
        elif not site.cap1 or site.sigma is None:
            reason = "Unesi kalibraciju i grešku vlage σ."
        elif soil is None:
            reason = "Nema MRC, FC i WP rastera u soil-data. Proveri --soil-dir."
        for t, cap in self.db.execute(
            "SELECT t,cap FROM samples WHERE node=? AND t BETWEEN ? AND ? ORDER BY t",
            (node, now - hours * 3600, now),
        ):
            r = None
            theta = site.theta(cap)
            if not reason and theta is not None:
                try:
                    r = soil.matric_pressure(
                        site.lat,
                        site.lon,
                        site.depth,
                        theta,
                        theta_sd=site.sigma / 100,
                        interpolate=True,
                    )
                    last = r
                    if t > now - 3600 and math.isfinite(r.pressure_kpa):
                        values.append(r.pressure_kpa)
                except (ValueError, ArithmeticError, OSError, RuntimeError) as exc:
                    reason = str(exc)
            points.append((t, 1 / cap if cap else math.nan, r))
        if not last and not reason:
            reason = "Nema uzoraka u opsegu kalibracije."
        return points, last, sum(values) / len(values) if values else None, reason
