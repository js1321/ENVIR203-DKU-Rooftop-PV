"""Offline reproduction checks for the ENVIR 203 study."""

import csv
import statistics
import subprocess
import sys
import unittest
from pathlib import Path

ROOT = Path(__file__).resolve().parent


def rows(name):
    with (ROOT / "results" / (name + ".csv")).open(
        encoding="utf-8-sig", newline=""
    ) as f:
        return list(csv.DictReader(f))


class Reproduction(unittest.TestCase):
    @classmethod
    def setUpClass(cls):
        subprocess.run([sys.executable, str(ROOT / "model.py")], check=True)

    def test_roofs(self):
        roofs = rows("roofs")
        self.assertEqual(len(roofs), 24)
        self.assertEqual(sum(int(r["modules"]) for r in roofs), 7152)
        self.assertAlmostEqual(sum(float(r["capacity_kWp"]) for r in roofs), 3289.92)

    def test_energy_balance(self):
        annual = float(rows("annual2025")[0]["LAD_kWh"])
        self.assertAlmostEqual(annual, 3404075.026, places=2)
        for name, size in [
            ("hourly2025", 8760),
            ("daily2025", 365),
            ("monthly2025", 12),
            ("roofs", 24),
        ]:
            data = rows(name)
            self.assertEqual(len(data), size)
            self.assertAlmostEqual(
                sum(float(r["LAD_kWh"]) for r in data), annual, places=2
            )

    def test_monthly_validation(self):
        data = rows("validation2024")
        self.assertEqual(len(data), 12)
        self.assertEqual(sum(int(r["DKU_kWh"]) for r in data), 33139)
        for key, expected in [
            ("physics_kWh", 758.1),
            ("OLS_holdout_kWh", 463.3),
            ("LAD_holdout_kWh", 454.4),
        ]:
            mae = statistics.mean(
                abs(float(r[key]) - float(r["DKU_kWh"])) for r in data
            )
            self.assertEqual(round(mae, 1), expected)

    def test_sensitivity(self):
        cases = {
            r["scenario"]: float(r["LAD_fixed_kWh"]) / 1e6 for r in rows("sensitivity")
        }
        self.assertAlmostEqual(cases["60% coverage"], 2.91717, places=5)
        self.assertAlmostEqual(cases["80% coverage"], 3.89146, places=5)

    def test_dashboard(self):
        html = (ROOT / "results" / "index.html").read_text(encoding="utf8")
        self.assertNotIn("DATA_HERE", html)
        self.assertIn("3404075.", html)
