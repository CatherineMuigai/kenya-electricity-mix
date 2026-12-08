import csv
import io
import subprocess
import sys
import tempfile
import unittest
from copy import deepcopy
from datetime import date
from decimal import Decimal
from pathlib import Path

from analyze import annual_mix, fuel_changes
from source import (
    DATA_DIR, DEMAND, LABEL, MANIFEST, ROOT, SNAPSHOT, TWH, YEAR,
    build_snapshot, check_balances, extract_kenya, normalize, read_snapshot, snapshot_bytes,
)


class KenyaMixTest(unittest.TestCase):
    @classmethod
    def setUpClass(cls):
        cls.raw = (DATA_DIR / SNAPSHOT).read_bytes()
        cls.source_rows = extract_kenya(cls.raw)
        cls.observations, cls.manifest, cls.residuals = read_snapshot()

    def test_anchored_2025_findings_and_denominators(self):
        years = annual_mix(self.observations)
        start, end = years[2020], years[2025]
        self.assertEqual(end.domestic, Decimal("15.303"))
        self.assertEqual(end.renewable_share.quantize(Decimal("0.1")), Decimal("90.9"))
        self.assertEqual(end.net_import_share.quantize(Decimal("0.1")), Decimal("9.1"))
        self.assertEqual(end.demand - start.demand, Decimal("4.634"))
        self.assertEqual(fuel_changes(start, end)[0], ("Solar", Decimal("1.444")))
        self.assertLess(years[2007].net_imports, 0)
        self.assertEqual(end.supply_residual, Decimal("0.001"))

    def test_extract_is_stable_and_ignores_another_country(self):
        sample = list(csv.DictReader(io.StringIO(self.raw.decode("utf-8"))))
        foreign = {**sample[-1], "ISO 3 code": "UGA", "Area": "Uganda"}
        buffer = io.StringIO()
        writer = csv.DictWriter(buffer, fieldnames=list(sample[-1]))
        writer.writeheader()
        writer.writerows([foreign, *reversed(sample)])
        snapshot, manifest = build_snapshot(
            buffer.getvalue().encode(), date(2026, 12, 1), date(2026, 12, 9)
        )
        self.assertEqual(snapshot, self.raw)
        self.assertEqual(manifest["snapshot_sha256"], self.manifest["snapshot_sha256"])

    def test_missing_zero_row_and_missing_year_are_rejected(self):
        without_zero = [r for r in self.source_rows if not (r[YEAR] == "2025" and r[LABEL] == "Nuclear")]
        without_year = [r for r in self.source_rows if r[YEAR] != "2020"]
        with self.assertRaisesRegex(ValueError, "2025 is missing Nuclear"):
            normalize(without_zero)
        with self.assertRaisesRegex(ValueError, "missing calendar year 2020"):
            normalize(without_year)

    def test_blank_imports_and_duplicates_are_rejected(self):
        missing_import = deepcopy(self.source_rows)
        row = next(r for r in missing_import if r[YEAR] == "2025" and r[LABEL] == "Net imports")
        row[TWH] = ""
        with self.assertRaisesRegex(ValueError, "published value"):
            normalize(missing_import)
        with self.assertRaisesRegex(ValueError, "duplicate year and source"):
            normalize([*self.source_rows, self.source_rows[0]])

    def test_small_rounding_residual_passes_and_large_gap_fails(self):
        self.assertIn((2025, DEMAND, Decimal("0.001")), self.residuals)
        altered = deepcopy(self.source_rows)
        next(r for r in altered if r[YEAR] == "2025" and r[LABEL] == DEMAND)[TWH] = "17.828"
        with self.assertRaisesRegex(ValueError, "balance gap"):
            check_balances(normalize(altered))

    def test_snapshot_manifest_rejects_modified_bytes(self):
        with tempfile.TemporaryDirectory() as working:
            folder = Path(working)
            (folder / MANIFEST).write_bytes((DATA_DIR / MANIFEST).read_bytes())
            (folder / SNAPSHOT).write_bytes(snapshot_bytes(self.source_rows) + b"\n")
            with self.assertRaisesRegex(ValueError, "SHA-256"):
                read_snapshot(folder)

    def test_cli_check_and_unknown_year_do_not_write(self):
        with tempfile.TemporaryDirectory() as working:
            output = Path(working) / "new-reports"
            command = [sys.executable, "-B", str(ROOT / "analyze.py"), "--output-dir", str(output)]
            check = subprocess.run([*command, "--check"], capture_output=True, text=True)
            self.assertEqual(check.returncode, 0, check.stderr)
            invalid = subprocess.run([*command, "--to-year", "2030"], capture_output=True, text=True)
            self.assertEqual(invalid.returncode, 1)
            self.assertIn("available years", invalid.stderr)
            self.assertFalse(output.exists())


if __name__ == "__main__":
    unittest.main()
