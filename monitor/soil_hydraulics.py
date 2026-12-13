#!/usr/bin/env python3
"""
Soil water retention from EU-SoilHydroGrids (250 m) tiles:
  water content (+ standard deviation)  ->  matric pressure (+ uncertainty range),
  together with field capacity (FC) and wilting point (WP) for the location.

Expected folder layout (as in your download):
    ROOT/EU_014_023/MRC_M_sl1_EU_014_023.tif     5 bands: theta_r, theta_s, alpha, n, m  (x 10,000)
    ROOT/EU_014_023/FC_M_sl1_EU_014_023.tif      1 band : field capacity
    ROOT/EU_014_023/WP_M_sl1_EU_014_023.tif      1 band : wilting point   (name pattern assumed)
    ... sl1..sl7 = depths 0, 5, 15, 30, 60, 100, 200 cm

Conventions
  * coordinates: lat, lon in decimal degrees (WGS84)  -- NOTE: lat first
  * water content: m3/m3
  * matric pressure: kPa, NEGATIVE (0 = saturated, -inf = at/below residual water content)
  * alpha in 1/cm, h in cm of water internally (1 cm H2O = 0.0980665 kPa)

Requires: geopandas, rasterio, numpy, shapely, pyproj
"""
from __future__ import annotations

import math
from dataclasses import dataclass, field
from pathlib import Path

import geopandas as gpd
import numpy as np
import rasterio
from pyproj import Transformer
from rasterio.merge import merge
from shapely.geometry import box

KPA_PER_CM = 0.0980665
LAYER_DEPTHS_CM = (0, 5, 15, 30, 60, 100, 200)      # sl1 .. sl7
PARAM_NAMES = ("theta_r", "theta_s", "alpha", "n", "m", "fc", "wp")


class NoSoilDataError(ValueError):
    """No valid soil data at the location/depth (sea, bedrock, outside coverage)."""


# ----------------------------------------------------------------------------
# Van Genuchten helpers (module level, usable on their own)
# ----------------------------------------------------------------------------
def van_genuchten_theta(h_cm, theta_r, theta_s, alpha, n, m=None):
    """theta(h) = theta_r + (theta_s - theta_r) / (1 + (alpha*|h|)^n)^m ; h in cm of water."""
    h = np.abs(np.asarray(h_cm, dtype="float64"))
    m = 1 - 1 / n if m is None else m
    return theta_r + (theta_s - theta_r) / (1 + (alpha * h) ** n) ** m


def theta_to_suction_cm(theta, theta_r, theta_s, alpha, n, m=None) -> float:
    """Inverse van Genuchten: suction (cm, >= 0) for a water content.

    theta >= theta_s -> 0 ;  theta <= theta_r -> inf.
    """
    m = 1 - 1 / n if m is None else m
    if theta >= theta_s:
        return 0.0
    if theta <= theta_r:
        return math.inf
    se = (theta - theta_r) / (theta_s - theta_r)
    return math.expm1(-math.log(se) / m) ** (1 / n) / alpha


def theta_to_pressure_kpa(theta, p: dict) -> float:
    """Matric pressure in kPa (<= 0) for water content `theta` given parameter dict `p`."""
    s = theta_to_suction_cm(theta, p["theta_r"], p["theta_s"], p["alpha"], p["n"], p["m"])
    return 0.0 if s == 0 else -s * KPA_PER_CM


# ----------------------------------------------------------------------------
@dataclass
class MatricPressureResult:
    pressure_kpa: float            # best estimate (<= 0)
    pressure_low_kpa: float        # dry end  : theta - n_sd*sd  (most negative, may be -inf)
    pressure_high_kpa: float       # wet end  : theta + n_sd*sd  (closest to 0)
    fc_theta: float                # field capacity, m3/m3
    wp_theta: float                # wilting point,  m3/m3
    fc_pressure_kpa: float         # pressure at FC according to the same curve
    wp_pressure_kpa: float         # pressure at WP according to the same curve
    theta: float
    theta_sd: float
    n_sd: float
    params: dict                   # parameters actually used (theta_r, theta_s, alpha, n, m, fc, wp)
    info: dict = field(default_factory=dict)     # layers / pixels used
    notes: list = field(default_factory=list)    # warnings and edge cases

    @property
    def pressure_range_kpa(self):
        return (self.pressure_low_kpa, self.pressure_high_kpa)


# ----------------------------------------------------------------------------
class SoilHydraulics:
    """
    Parameters
    ----------
    root         folder containing the EU_xxx_yyy tile folders
    stat         statistic letter in the file names (the 'M' in MRC_M_sl1_...)
    mrc_scale    stored value * mrc_scale = true value for the MRC bands   (x10,000 -> 1e-4)
    fc_wp_scale  same for the FC and WP rasters. 0.01 is an ASSUMPTION based on the sample
                 (values 34-39 -> 0.34-0.39); confirm in the dataset paper.
    search_px    interpolate=False only: if the pixel containing the point is nodata, take
                 the nearest valid pixel within this many pixels (0 = off)
    layer_fallback  interpolate=False only: if the nearest depth layer has no data (e.g. bedrock
                 above the layer), use the other adjacent layer and add a note (True), or
                 raise NoSoilDataError (False)
    log_alpha    interpolate alpha in log10 space instead of linearly (default: linear)
    """

    def __init__(self, root, stat="M", mrc_scale=1e-4, fc_wp_scale=0.01,
                 search_px=0, layer_fallback=True, log_alpha=False):
        self.root = Path(root)
        self.stat = stat
        self.mrc_scale = mrc_scale
        self.fc_wp_scale = fc_wp_scale
        self.search_px = int(search_px)
        self.layer_fallback = layer_fallback
        self.log_alpha = log_alpha
        self._build_index()

    # ---------------------------------------------------------------- index
    def _path(self, var: str, layer: int, folder: str, tid: str) -> Path:
        return Path(folder) / f"{var}_{self.stat}_sl{layer}_EU_{tid}.tif"

    def _build_index(self) -> None:
        files = sorted(self.root.rglob(f"MRC_{self.stat}_sl1_EU_*.tif"))
        if not files:
            raise FileNotFoundError(f"No MRC_{self.stat}_sl1_EU_*.tif found under {self.root}")
        recs, crs, grid = [], None, None
        for f in files:
            with rasterio.open(f) as s:
                if s.count != 5:
                    raise ValueError(f"{f} has {s.count} bands, expected 5")
                if crs is None:
                    crs = s.crs
                    grid = (s.transform.c, s.transform.f, s.transform.a, -s.transform.e)
                elif s.crs != crs:
                    raise ValueError(f"CRS differs in {f}")
                x0, y0, rx, ry = grid
                if (abs((s.transform.c - x0) / rx - round((s.transform.c - x0) / rx)) > 1e-6 or
                        abs((y0 - s.transform.f) / ry - round((y0 - s.transform.f) / ry)) > 1e-6):
                    raise ValueError(f"{f} is not aligned to the common pixel grid")
                recs.append({"folder": str(f.parent), "tid": f.stem.split("_EU_")[1],
                             "geometry": box(*s.bounds)})
        self._tiles = gpd.GeoDataFrame(recs, geometry="geometry", crs=crs)
        self._x0, self._y0, self._rx, self._ry = grid
        self._to_xy = Transformer.from_crs("EPSG:4326", self._tiles.crs, always_xy=True).transform
        self._coverage = self._tiles.geometry.union_all() if hasattr(
            self._tiles.geometry, "union_all") else self._tiles.unary_union

        # make sure FC and WP files exist next to the MRC files (WP naming is assumed)
        first = self._tiles.iloc[0]
        missing = [str(self._path(v, 1, first.folder, first.tid)) for v in ("MRC", "FC", "WP")
                   if not self._path(v, 1, first.folder, first.tid).exists()]
        if missing:
            raise FileNotFoundError(
                "Expected file(s) not found (check the naming pattern in _path()): " + ", ".join(missing))

    # ------------------------------------------------------------ raster I/O
    @staticmethod
    def _valid_mask(raw, nodata):
        if nodata is None:
            return np.ones(raw.shape[1:], bool)
        if np.isnan(nodata):
            return ~np.isnan(raw).any(axis=0)
        return (raw != nodata).all(axis=0)

    def _read_var(self, var, layer, hits, bounds, nrows, ncols, scale):
        paths = [p for p in (self._path(var, layer, r.folder, r.tid) for r in hits.itertuples())
                 if p.exists()]
        if not paths:
            return None
        srcs = [rasterio.open(p) for p in paths]
        try:
            nodata = srcs[0].nodata
            raw, _ = merge(srcs, bounds=bounds, nodata=nodata)
        finally:
            for s in srcs:
                s.close()
        if raw.shape[1:] != (nrows, ncols):
            raise RuntimeError(f"Unexpected block shape {raw.shape} for {var} sl{layer}")
        data = raw.astype("float64") * scale
        data[:, ~self._valid_mask(raw, nodata)] = np.nan
        return data

    def _read_block(self, layer, col0, row0, ncols, nrows):
        """(7, nrows, ncols) array [theta_r, theta_s, alpha, n, m, fc, wp]; NaN where invalid.
        col0/row0 are global pixel indices relative to the reference grid."""
        minx = self._x0 + col0 * self._rx
        maxx = minx + ncols * self._rx
        maxy = self._y0 - row0 * self._ry
        miny = maxy - nrows * self._ry
        out = np.full((7, nrows, ncols), np.nan)
        probe = box(minx + 1, miny + 1, maxx - 1, maxy - 1)    # 1 m shrink: ignore edge-touching tiles
        hits = self._tiles[self._tiles.intersects(probe)]
        if hits.empty:
            return out
        bounds = (minx, miny, maxx, maxy)
        parts = [self._read_var("MRC", layer, hits, bounds, nrows, ncols, self.mrc_scale),
                 self._read_var("FC", layer, hits, bounds, nrows, ncols, self.fc_wp_scale),
                 self._read_var("WP", layer, hits, bounds, nrows, ncols, self.fc_wp_scale)]
        if any(p is None for p in parts):
            return out
        stack = np.concatenate(parts, axis=0)
        bad = (np.isnan(stack).any(axis=0) | (stack[1] <= 0) | (stack[2] <= 0)
               | (stack[5] <= 0) | (stack[6] <= 0))
        stack[:, bad] = np.nan
        if self.log_alpha:
            stack[2] = np.log10(stack[2])
        return stack

    # ----------------------------------------------------------- sampling
    def _sample(self, layer, x, y, interpolate):
        """Parameter vector (7,) for one layer at projected point (x, y), or None."""
        if interpolate:                       # bilinear between the 4 surrounding pixel centres
            u = (x - self._x0) / self._rx - 0.5
            v = (self._y0 - y) / self._ry - 0.5
            c0, r0 = math.floor(u), math.floor(v)
            fu, fv = u - c0, v - r0
            blk = self._read_block(layer, c0, r0, 2, 2)
            w = np.array([[(1 - fv) * (1 - fu), (1 - fv) * fu],
                          [fv * (1 - fu), fv * fu]])
            ok = ~np.isnan(blk[0])
            if not ok.any():
                return None
            wv = w * ok
            if wv.sum() < 1e-9:               # point sits on an invalid pixel centre: its valid
                wv = ok.astype(float)         # neighbours all have ~zero weight -> weight them equally
            vec = np.nansum(blk * wv, axis=(1, 2)) / wv.sum()
            return vec, {"pixels_used": int(ok.sum()), "pixels_total": 4}

        s = self.search_px                    # pixel containing the point (+ optional search)
        col = math.floor((x - self._x0) / self._rx)
        row = math.floor((self._y0 - y) / self._ry)
        blk = self._read_block(layer, col - s, row - s, 2 * s + 1, 2 * s + 1)
        ok = ~np.isnan(blk[0])
        if not ok.any():
            return None
        rr, cc = np.nonzero(ok)
        cx = self._x0 + (col - s + cc + 0.5) * self._rx
        cy = self._y0 - (row - s + rr + 0.5) * self._ry
        d = np.hypot(cx - x, cy - y)
        k = int(np.argmin(d))
        return blk[:, rr[k], cc[k]], {"dist_m": float(d[k])}

    @staticmethod
    def _bracket(depth_cm):
        """(lower layer, upper layer, weight of the deeper layer); layers are 1-based."""
        d = LAYER_DEPTHS_CM
        if not (d[0] <= depth_cm <= d[-1]):
            raise ValueError(f"depth_cm must be between {d[0]} and {d[-1]} cm (got {depth_cm})")
        for i, di in enumerate(d):
            if depth_cm == di:
                return i + 1, i + 1, 0.0
            if depth_cm < di:
                return i, i + 1, (depth_cm - d[i - 1]) / (di - d[i - 1])
        raise AssertionError

    # ------------------------------------------------------------ parameters
    def get_parameters(self, lat, lon, depth_cm, interpolate=False):
        """Return (params dict, info dict). See class docstring for the rules."""
        if not (-90 <= lat <= 90 and -180 <= lon <= 180):
            raise ValueError("lat must be in [-90, 90] and lon in [-180, 180] (lat comes first)")
        lo, hi, w_hi = self._bracket(depth_cm)            # validates the depth first
        x, y = self._to_xy(lon, lat)
        if not self._coverage.covers(gpd.points_from_xy([x], [y])[0]):
            raise NoSoilDataError(f"({lat}, {lon}) is outside the tile coverage")

        if lo == hi:
            cands = [(lo, 1.0)]
        elif interpolate:
            cands = [(lo, 1 - w_hi), (hi, w_hi)]
        else:                                  # nearest layer first (tie -> shallower)
            cands = [(hi, 1.0), (lo, 1.0)] if w_hi > 0.5 else [(lo, 1.0), (hi, 1.0)]
            if not self.layer_fallback:
                cands = cands[:1]

        notes, used = [], []
        for layer, w in cands:
            res = self._sample(layer, x, y, interpolate)
            if res is None:
                notes.append(f"sl{layer} ({LAYER_DEPTHS_CM[layer - 1]} cm): no valid data here "
                             f"(bedrock / water / nodata)")
                continue
            used.append((layer, w, res[0], res[1]))
            if not interpolate:
                break                          # first valid layer only
        if not used:
            hint = "" if interpolate or self.search_px else " Hint: search_px > 0 or interpolate=True may help."
            raise NoSoilDataError(f"No valid soil data at ({lat}, {lon}) for depth {depth_cm} cm. "
                                  + "; ".join(notes) + "." + hint)

        wsum = sum(w for _, w, _, _ in used)
        vec = sum(w * v for _, w, v, _ in used) / wsum
        if self.log_alpha:
            vec[2] = 10 ** vec[2]
        if not interpolate and used[0][0] != cands[0][0]:
            notes.append(f"nearest layer unavailable; used sl{used[0][0]} instead")
        if interpolate and len(used) < len(cands):
            notes.append("only one valid layer available; no depth interpolation applied")

        params = dict(zip(PARAM_NAMES, (float(v) for v in vec)))
        info = {"interpolate": bool(interpolate), "depth_cm": depth_cm,
                "layers_used": [{"layer": l, "layer_depth_cm": LAYER_DEPTHS_CM[l - 1],
                                 "weight": w / wsum, **extra} for l, w, _, extra in used]}
        if interpolate and any(e["pixels_used"] < 4 for _, _, _, e in used):
            notes.append("some neighbouring pixels were nodata; weights renormalised over valid pixels")
        notes += self._check_params(params)
        info["notes"] = notes
        return params, info

    @staticmethod
    def _check_params(p):
        if p["theta_r"] >= p["theta_s"] or p["n"] <= 0 or p["m"] <= 0:
            raise ValueError(f"Invalid van Genuchten parameters {p}: check band order / scale factors")
        notes = []
        if p["n"] <= 1:
            notes.append("n <= 1: unusual, check scale factors")
        if abs(p["m"] - (1 - 1 / p["n"])) > 0.02:
            notes.append("m differs from 1 - 1/n: check band order / scale factors")
        if not (0 < p["wp"] < p["fc"] <= 1) or p["fc"] > p["theta_s"] + 0.02:
            notes.append("FC/WP look inconsistent (WP < FC <= theta_s expected): check fc_wp_scale")
        return notes

    # ------------------------------------------------------------- interface
    def matric_pressure(self, lat, lon, depth_cm, theta, theta_sd=0.0,
                        interpolate=False, n_sd=1.0) -> MatricPressureResult:
        """
        Convert a water content measurement to matric pressure with an uncertainty range.

        lat, lon      decimal degrees (lat first)
        depth_cm      measurement depth, 0-200 cm
        theta         measured/estimated volumetric water content, m3/m3
        theta_sd      its standard deviation, m3/m3
        interpolate   False: parameters of the pixel containing the point and the nearest depth layer
                      True : bilinear between the 4 surrounding pixels and linear between the two
                             adjacent depth layers (invalid pixels/layers are left out and the
                             weights renormalised)
        n_sd          range = theta -/+ n_sd * theta_sd  (1 ~ 68 %, 2 ~ 95 % for a normal error)

        Only the water-content uncertainty is propagated; uncertainty of the map parameters is not.
        """
        if not (0 <= theta <= 1):
            raise ValueError("theta must be a volumetric water content in [0, 1] (m3/m3)")
        if theta_sd < 0 or n_sd < 0:
            raise ValueError("theta_sd and n_sd must be >= 0")

        p, info = self.get_parameters(lat, lon, depth_cm, interpolate)
        notes = info.pop("notes")

        th_dry, th_wet = theta - n_sd * theta_sd, theta + n_sd * theta_sd
        best = theta_to_pressure_kpa(theta, p)
        low = theta_to_pressure_kpa(th_dry, p)      # drier  -> more negative
        high = theta_to_pressure_kpa(th_wet, p)     # wetter -> closer to 0

        if theta > p["theta_s"]:
            notes.append("theta exceeds the map's theta_s: reported as 0 kPa (map may underestimate "
                         "saturation at this site, or the sensor reads high)")
        if th_wet >= p["theta_s"]:
            notes.append("wet end of the range reaches saturation (0 kPa)")
        if th_dry <= p["theta_r"]:
            notes.append("dry end of the range is at/below theta_r: pressure unbounded (-inf)")

        return MatricPressureResult(
            pressure_kpa=best, pressure_low_kpa=low, pressure_high_kpa=high,
            fc_theta=p["fc"], wp_theta=p["wp"],
            fc_pressure_kpa=theta_to_pressure_kpa(p["fc"], p),
            wp_pressure_kpa=theta_to_pressure_kpa(p["wp"], p),
            theta=theta, theta_sd=theta_sd, n_sd=n_sd, params=p, info=info, notes=notes)


if __name__ == "__main__":
    sh = SoilHydraulics("path/to/EU_SoilHydroGrids_250m")
    r = sh.matric_pressure(lat=44.80, lon=20.46, depth_cm=20, theta=0.27, theta_sd=0.02,
                           interpolate=True)
    print(f"matric pressure: {r.pressure_kpa:.1f} kPa  "
          f"(range {r.pressure_low_kpa:.1f} .. {r.pressure_high_kpa:.1f})")
    print(f"FC {r.fc_theta:.3f} ({r.fc_pressure_kpa:.1f} kPa)   WP {r.wp_theta:.3f} ({r.wp_pressure_kpa:.1f} kPa)")
    print("params:", r.params)
    print("notes:", r.notes)
