import tempfile
import unittest
import math
from pathlib import Path

import numpy as np
import rasterio
from rasterio.transform import from_origin
from measurements import DemoSoil, History, Site, load_soil, references, report


class DashboardTests(unittest.TestCase):
    def setUp(self):
        self.h = History(":memory:")
        self.addCleanup(self.h.db.close)
        self.site = Site(0, 0, 2.5, 10, 1, 3000, 10, 1000, 40)
        self.h.save("A", self.site)

    def test_radio(self):
        packet = {
            "from": 123,
            "id": 5,
            "decoded": {"text": "SZ-SENZOR-01 #8 1000,100,0,44 0,105,0,45"},
        }
        r = report(packet, {})
        self.h.add(*r)
        self.h.add(*r)
        self.h.add(*report(dict(packet, **{"from": 124}), {}))
        self.assertEqual(len(self.h.sites()), 3)
        pts, _, avg, _ = self.h.series("!0000007b", Site(), None, r[2])
        self.assertEqual([p[0] for p in pts], [r[2] - 10, r[2]])
        self.assertEqual(pts[0][1], 0.001)
        self.assertTrue(math.isnan(pts[1][1]))
        self.assertIsNone(avg)
        self.assertIsNone(report(dict(packet, channel=1), {}))

    def test_hour(self):
        for i, t in enumerate([100, 3700, 3710]):
            self.h.add("A", i, t, [(1500 + i * 50, 0, 0, 44)])
        pts, _, avg, _ = self.h.series("A", self.site, DemoSoil(), 3710, 6)
        self.assertAlmostEqual(avg, sum(p[2].pressure_kpa for p in pts[1:]) / 2)
        self.assertIsNone(self.site.theta(99))
        self.assertIsNone(self.site.theta(0))
        with self.assertRaises(ValueError):
            Site(lat=10).validate()

    @unittest.skipUnless(
        (Path(__file__).resolve().parents[1] / "soil-data" / "EU_054_009").is_dir(),
        "Bez EU rastera",
    )
    def test_repository_soil(self):
        grids = load_soil()
        for j, (lat, lon) in enumerate(
            [(44.808, 20.44), (44.79, 20.47), (44.812, 20.50)]
        ):
            site = Site(lat, lon, 15 + j * 5, 10, 1, 2000, 20, 1000, 50)
            self.h.add("A", j, 100 + j, [(1500, 0, 0, 44)])
            _, last, avg, error = self.h.series("A", site, grids, 100 + j)
            self.assertFalse(error, error)
            fc, wp = references(grids, site)
            self.assertLess(wp, avg)
            self.assertLess(avg, fc)
            self.assertLess(last.pressure_low_kpa, avg)
            self.assertLess(avg, last.pressure_high_kpa)
            if j == 0:
                self.assertAlmostEqual(avg, -46.35, places=2)

    def test_rasters(self):
        with tempfile.TemporaryDirectory() as tmp:
            monitor = Path(tmp) / "monitor"
            monitor.mkdir()
            folder = Path(tmp) / "soil-data" / "EU_014_023"
            folder.mkdir(parents=True)
            for layer in (1, 2):
                for name, bands in dict(
                    MRC=[500, 4800, 100, 15000, 3333], FC=[28 + layer * 2], WP=[13]
                ).items():
                    path = folder / f"{name}_M_sl{layer}_EU_014_023.tif"
                    with rasterio.open(
                        path,
                        "w",
                        driver="GTiff",
                        width=4,
                        height=4,
                        count=len(bands),
                        dtype="int32",
                        crs="EPSG:3857",
                        nodata=-9999,
                        transform=from_origin(-500, 500, 250, 250),
                    ) as ds:
                        ds.write(np.tile(np.array(bands)[:, None, None], (1, 4, 4)))
            self.h.add("A", 1, 100, [(1500, 0, 0, 44)] * 2)
            grids = load_soil(monitor=monitor)
            limits = references(grids, Site(0, 0, 2.5))
            self.assertIsNone(references(grids, Site()))
            self.assertEqual(limits, references(load_soil(folder), self.site))
            _, last, avg, error = self.h.series("A", self.site, grids, 100)
            self.assertEqual(limits, (last.fc_pressure_kpa, last.wp_pressure_kpa))
            folder.parent.rename(monitor / "soil-data")
            self.assertEqual(limits, references(load_soil(monitor=monitor), self.site))
            self.assertFalse(error, error)
            self.assertAlmostEqual(last.theta, 0.25)
            self.assertAlmostEqual(last.fc_theta, 0.31)
            self.assertLess(last.wp_pressure_kpa, avg)
            self.assertLess(avg, last.fc_pressure_kpa)
            self.assertLess(last.pressure_low_kpa, avg)
            self.assertLess(avg, last.pressure_high_kpa)
