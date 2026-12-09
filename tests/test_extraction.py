import csv
import tempfile
import unittest
from pathlib import Path
from unittest.mock import patch

from src.root_key_extraction import extract


class ExtractionTests(unittest.TestCase):
    def test_missing_root_layout_clears_identifiers_and_preserves_csv_shape(self):
        def parse(line, layout):
            if layout == "completion":
                return {"WB-OIL-CODE": "O", "WB-OIL-LSE-NBR": "00123"}
            return {"remarks": line[2:]}

        with tempfile.TemporaryDirectory() as folder:
            root = Path(folder)
            source = root / "records.txt"
            source.write_text('04early\n02\n04during\n01\n04after\n')
            with patch("src.root_key_extraction.load_copybooks", return_value={"02": "completion", "04": "child"}), \
                 patch("src.root_key_extraction.parse_record", side_effect=parse):
                counts = extract(source, root, root)
            self.assertEqual(counts, {"02": 1, "04": 3})
            with (root / "04_WBRMKS_out.csv").open(newline="") as handle:
                rows = list(csv.DictReader(handle))
            self.assertEqual([r["LEASE_NO"] for r in rows], ["", "00123", ""])
            self.assertEqual([r["LineNumber"] for r in rows], ["1", "3", "5"])
            self.assertTrue(all(None not in r.values() for r in rows))

    def test_invalid_completion_preserves_previous_export(self):
        with tempfile.TemporaryDirectory() as folder:
            root = Path(folder)
            output = root / "02_WBCOMPL_out.csv"
            output.write_text("previous output")
            source = root / "records.txt"
            source.write_text("02\n02\n")
            rows = [{"WB-OIL-CODE": "O"}, {"WB-OIL-CODE": "?"}]
            with patch("src.root_key_extraction.load_copybooks", return_value={"02": "test"}), \
                 patch("src.root_key_extraction.parse_record", side_effect=rows):
                with self.assertRaises(ValueError):
                    extract(source, root, root)
            self.assertEqual(output.read_text(), "previous output")
