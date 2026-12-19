"""Regression checks for the provenance layer's public boundary."""
import copy
import json
import unittest

from scripts.build_observations import ROOT, render, validate


class TestPublicObservations(unittest.TestCase):
    def setUp(self):
        self.directory = json.loads((ROOT / "data/shanghai.json").read_text(encoding="utf-8"))
        self.data = json.loads((ROOT / "data/observations.json").read_text(encoding="utf-8"))

    def test_render_matches_committed_public_page(self):
        expected = (ROOT / "docs/observations.md").read_text(encoding="utf-8")
        self.assertEqual(render(self.data, self.directory), expected)
        self.assertGreater(len(self.data["rows"]), 0)

    def test_invalid_id_and_duplicate_are_rejected(self):
        self.data["rows"].append(copy.deepcopy(self.data["rows"][0]))
        with self.assertRaises(ValueError):
            validate(self.data, self.directory)
        self.data["rows"][-1]["lei"] = "unknown"
        with self.assertRaises(ValueError):
            validate(self.data, self.directory)

    def test_private_document_field_and_source_are_rejected(self):
        self.data["rows"][0]["internal_id"] = "example"
        with self.assertRaises(ValueError):
            validate(self.data, self.directory)
        del self.data["rows"][0]["internal_id"]
        for suffix in ("?token=example", ""):
            self.data["rows"][0]["source"] = (
                "https://www.shanghai.gov.cn/doc" + suffix if suffix else "https://private.example/doc")
            with self.assertRaises(ValueError):
                validate(self.data, self.directory)

    def test_address_cannot_replace_district(self):
        row = next(r for r in self.data["rows"] if r["kind"] == "district_candidate")
        row["value"] += " 123号"
        with self.assertRaises(ValueError):
            validate(self.data, self.directory)
