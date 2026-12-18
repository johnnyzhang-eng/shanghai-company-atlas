"""Replay the flow on six observations, then independently sum the shipped cube."""

import csv
import json
import sqlite3
import tempfile
import unittest
from collections import Counter
from pathlib import Path

from scripts.aggregate import BATCH, GROUPS, TAGS, aggregate, source_group


class Replay(unittest.TestCase):
    def setUp(self):
        temp = tempfile.TemporaryDirectory()
        self.addCleanup(temp.cleanup)
        folder = Path(temp.name)
        self.campus = folder / "campus.csv"
        self.foreign = folder / "foreign.csv"
        self.fortune = folder / "reviewed.tsv"
        self.campus.write_text("uid,campus\nx1,是\nx2,\n", encoding="utf-8")
        self.foreign.write_text("编号,外资\nR1,U\nR2,B\nR3,U\n", encoding="utf-8")
        self.fortune.write_text("并表母公司\t4\tSampleTwo\n", encoding="utf-8")
        self.db = sqlite3.connect(":memory:")
        self.addCleanup(self.db.close)
        self.db.executescript("""
            CREATE TABLE company_view(id, k, u_id, company_name);
            INSERT INTO company_view VALUES ('R1','alpha','x1','SampleOne'),
              ('R2','beta','x2','SampleTwo'),('R3','gamma','','SampleThree');
            CREATE TABLE o04(doc, norm);
            INSERT INTO o04 VALUES (1,'alpha'),(1,'alpha'),(2,'alpha'),
              (1,'beta'),(3,'outside'),(4,'elsewhere'),(5,'gamma');
            CREATE TABLE d04(doc, url);
            INSERT INTO d04 VALUES (1,'https://stcsm.sh.gov.cn/one'),
              (2,'https://data.sh.gov.cn/two'),(4,'https://hidden.example/do-not-print'),
              (5,'');
            CREATE TABLE field_evidence(k, field, url);
            INSERT INTO field_evidence VALUES ('alpha','校招日程','https://one.example'),
              ('gamma','校招历史','https://activities.example'),
              ('beta','科技型中小企业入库','https://two.example'),
              ('beta','科技型中小企业立项项目题名','https://three.example');
            CREATE TABLE jobs(k, channel, url);
            INSERT INTO jobs VALUES ('beta','企业招聘系统在列','https://boards.example');
            CREATE TABLE nature_evidence(k, tag, value, url);
            INSERT INTO nature_evidence VALUES
              ('alpha','groupout','最终并表母公司 SampleOne 的总部地址地区为某地（HK）',
                  'https://api.gleif.org/api/v1/lei-records/1'),
              ('beta','groupout','直接并表母公司 SampleTwo 的总部地址地区为某地（FR）',
                  'https://api.gleif.org/api/v1/lei-records/2');
        """)
        self.db.execute("INSERT INTO d04 VALUES (3, ?)", (next(iter(BATCH)),))

    def replay(self):
        return aggregate(self.db, self.campus, self.foreign, self.fortune)

    def test_row_record_and_tag_dimensions_are_distinct(self):
        result = self.replay()
        self.assertEqual(result["outside"], [0, 0, 1, 0, 0, 1])
        self.assertEqual(result["outsideDetail"][0]["year"], 2024)
        self.assertNotIn("sourceUrl", result["outsideDetail"][1])
        self.assertEqual(result["cells"], [
            {"r": [0, 0, 0, 0, 0, 0], "h": 0, "n": 1, "t": [1, 0, 0, 0, 0, 0, 1, 0]},
            {"r": [1, 0, 0, 0, 0, 0], "h": 1, "n": 1, "t": [0, 1, 1, 1, 1, 1, 0, 1]},
            {"r": [2, 1, 0, 0, 0, 0], "h": 2, "n": 1, "t": [1, 0, 0, 0, 0, 0, 1, 0]},
        ])
        for token in ["R1", "Sample", "alpha", "hidden.example", "do-not-print"]:
            self.assertNotIn(token, json.dumps(result))

    def test_same_source_vector_and_flags_count_once_per_record(self):
        self.db.execute("INSERT INTO company_view VALUES ('R4','delta','','SampleFour')")
        self.db.execute("INSERT INTO field_evidence VALUES ('delta','校招日程','https://extra.example')")
        with self.foreign.open("a", encoding="utf-8") as stream:
            csv.writer(stream).writerow(["R4", "U"])
        self.assertEqual(self.replay()["cells"][0]["n"], 2)

    def test_duplicate_join_keys_fail_before_inflating_counts(self):
        self.db.execute("INSERT INTO company_view VALUES ('R4','alpha','','SampleFour')")
        with self.assertRaisesRegex(ValueError, "Directory keys"):
            self.replay()
        self.db.execute("DELETE FROM company_view WHERE id='R4'")
        self.db.execute("INSERT INTO d04 VALUES (1, 'https://other.example')")
        with self.assertRaisesRegex(ValueError, "Document keys"):
            self.replay()

    def test_unknown_or_missing_labels_rejected(self):
        for data in ["uid,campus\nx1,是\n", "uid,campus\nx1,是\nx1,是\n",
                     "uid,campus\nx1,是\nx2,unknown\n"]:
            with self.subTest(data=data):
                self.campus.write_text(data, encoding="utf-8")
                with self.assertRaises(ValueError):
                    self.replay()

    def test_ambiguous_ranking_link_rejected(self):
        self.db.execute("UPDATE company_view SET company_name='SampleTwo' WHERE id='R1'")
        with self.assertRaisesRegex(ValueError, "Ambiguous"):
            self.replay()

    def test_domain_suffix_must_start_on_a_label_boundary(self):
        self.assertEqual(source_group("reports.sse.com.cn"), 3)
        self.assertEqual(source_group("api.gleif.org"), 4)
        self.assertEqual(source_group("notgleif.org"), 5)


class PublishedCounts(unittest.TestCase):
    def test_histogram_reconciles_without_private_inputs(self):
        path = Path(__file__).resolve().parents[1] / "data" / "flow.json"
        result = json.loads(path.read_text(encoding="utf-8"))
        self.assertEqual(set(result), {"groups", "tags", "cells", "outside", "outsideDetail"})
        self.assertEqual(result["groups"], GROUPS)
        self.assertEqual(result["tags"], TAGS)
        website_counts, sources, tags = Counter(), Counter(), Counter()
        for cell in result["cells"]:
            self.assertEqual(set(cell), {"r", "h", "t", "n"})
            r, h, t, n = (cell[k] for k in ("r", "h", "t", "n"))
            self.assertTrue(all(type(v) is int and v >= 0 for v in [*r, h, *t, n]))
            self.assertTrue(n > 0 and len(r) == 6 and len(t) == 8 and max(t) <= 1)
            self.assertTrue(sum(v > 0 for v in r) <= h <= sum(r))
            website_counts[h] += n
            for i, count in enumerate(r):
                sources[i] += n * count
            for i, bit in enumerate(t):
                tags[i] += n * bit
        self.assertEqual(website_counts.total(), 215568)
        self.assertEqual(website_counts.total() - website_counts[0], 185534)
        self.assertEqual(website_counts.total() - website_counts[0] - website_counts[1], 78430)
        self.assertEqual(sources.total(), 492944)
        self.assertEqual([tags[i] for i in range(8)], [3875, 5013, 169, 17151, 5393, 118, 205, 80])
        batches = Counter()
        self.assertEqual(len(result["outsideDetail"]), 16)
        for item in result["outsideDetail"]:
            self.assertEqual(set(item), {"source", "label", "n", "year", "sourceUrl"})
            self.assertIn(item["sourceUrl"], BATCH)
            batches[item["source"]] += item["n"]
        self.assertEqual([batches[i] for i in range(6)], result["outside"])
        self.assertEqual(sources.total() + batches.total(), 789987)
