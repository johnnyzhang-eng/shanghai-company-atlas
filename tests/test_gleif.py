"""Offline checks for the GLEIF filter, pagination and public sample."""
import json
import unittest
from datetime import date
from unittest.mock import patch

from scripts import fetch_gleif as g


def record(number=1, name="示例（上海）有限公司"):
    prefix = f"{number:018d}"
    lei = f"{prefix}{98 - int(prefix + '00') % 97:02d}"
    address = {"country": "CN", "region": "CN-SH", "city": "上海市",
               "addressLines": ["上海市闵行区示例路12号"]}
    entity = {"category": "GENERAL", "status": "ACTIVE", "legalName": {"name": name},
              "legalAddress": address,
              "headquartersAddress": {"country": "CN", "region": "CN-BJ", "city": "朝阳区"},
              "otherNames": [
                  {"name": "Old name", "language": "en", "type": "PREVIOUS_LEGAL_NAME"},
                  {"name": "Example Co.", "language": "en", "type": "ALTERNATIVE_LANGUAGE_LEGAL_NAME"},
              ]}
    return {"id": lei, "attributes": {"lei": lei, "entity": entity,
                                     "registration": {"status": "LAPSED"}}}


def page(number):
    return {"links": {"first": g.url(1)},
            "meta": {"goldenCopy": {"publishDate": "2025-12-31T16:00:00Z"},
                     "pagination": {"currentPage": number, "lastPage": 2, "perPage": 1,
                                    "from": number, "to": number, "total": 2}},
            "data": [record(number, ("乙有限公司", "一有限公司")[number - 1])]}


class GLEIFTests(unittest.TestCase):
    def test_legal_address_and_hq_are_distinct_and_lapsed_is_retained(self):
        raw = record()
        self.assertEqual(g.company(raw), {
            "id": raw["id"], "name": "示例（上海）有限公司", "en": "Example Co.",
            "district": "闵行区", "status": "LAPSED", "hq": "北京市",
        })

    def test_exclude_branches_products_contacts_and_non_companies(self):
        for name in ("示例有限公司上海分行", "示例有限公司上海分公司", "示例支公司",
                     "示例有限公司集合资产管理计划", "示例基金产品管理公司", "示例合伙企业",
                     "示例@invalid.example 有限公司", "示例路50号有限公司", "示例123456789有限公司"):
            with self.subTest(name=name):
                self.assertIsNone(g.company(record(name=name)))
        self.assertIsNotNone(g.company(record(name="示例基金管理有限公司")))

    def test_entity_and_address_requirements_are_independent(self):
        for change in ({"category": "FUND"}, {"category": "SOLE_PROPRIETOR"},
                       {"category": "BRANCH"}, {"status": "INACTIVE"}):
            raw = record()
            raw["attributes"]["entity"].update(change)
            self.assertIsNone(g.company(raw))
        for change in ({"country": "DE"}, {"region": "CN-JS"}, {"city": "BEIJING"}):
            raw = record()
            entity = raw["attributes"]["entity"]
            entity["legalAddress"].update(change)
            entity["headquartersAddress"]["region"] = "CN-SH"
            self.assertIsNone(g.company(raw))

    def test_conflicting_or_nonspecific_locations_are_blank(self):
        for lines in ([], ["示例路12号"], ["上海市闵行区"], ["黄浦区", "静安区"]):
            self.assertEqual(g.district({"city": "黄浦区", "addressLines": lines}), "")
        self.assertEqual(g.hq_city({"city": "示例路12号"}), "")

    def test_discard_previous_names_and_unsafe_aliases(self):
        raw = record()
        entity = raw["attributes"]["entity"]
        entity["otherNames"][-1]["name"] = "test@example.org"
        entity["transliteratedOtherNames"] = [{"name": "shi li"}]
        self.assertEqual(g.company(raw)["en"], "")

    @patch.object(g, "PAGE_SIZE", 1)
    def test_consistent_snapshot_sort_and_local_date(self):
        sample = g.build(page)
        self.assertEqual(sample["date"], "2026-01-01")
        self.assertEqual([r["name"] for r in sample["rows"]], ["一有限公司", "乙有限公司"])

    @patch.object(g, "PAGE_SIZE", 1)
    def test_fail_closed_on_changed_incomplete_or_duplicate_pages(self):
        for failure in ("time", "missing", "query", "duplicate", "id", "total"):
            second = page(2)
            if failure == "time":
                second["meta"]["goldenCopy"]["publishDate"] = "2026-01-01T08:00:00Z"
            elif failure == "missing":
                second["data"] = []
            elif failure == "query":
                second["links"]["first"] = g.url(2)
            elif failure == "duplicate":
                second["data"] = [record(1)]
            elif failure == "id":
                second["data"][0]["id"] = "X" * 20
            else:
                second["meta"]["pagination"]["total"] += 1
            with self.subTest(failure=failure), self.assertRaises(ValueError):
                g.build(lambda i: page(1) if i == 1 else second)

    def test_checked_in_sample_is_minimal_and_consistent(self):
        sample = json.loads((g.ROOT / "data" / "shanghai.json").read_text(encoding="utf-8"))
        self.assertEqual(sample["source"], g.url(1))
        self.assertEqual(sample["license"], "CC0-1.0")
        date.fromisoformat(sample["date"])
        rows = sample["rows"]
        self.assertTrue(0 < len(rows) <= sample["sourceCount"])
        self.assertEqual(len(rows), len({row["id"] for row in rows}))
        self.assertEqual(rows, sorted(rows, key=lambda r: (r["name"], r["id"])))
        for row in rows:
            self.assertEqual(set(row), {"id", "name", "en", "hq", "district", "status"})
            self.assertTrue(g.valid_lei(row["id"]))
            self.assertTrue(row["name"].endswith("公司") and g.safe_name(row["name"]))
            self.assertFalse(row["name"].endswith("分公司"))
            self.assertTrue(not row["en"] or g.safe_name(row["en"]))
            self.assertIn(row["district"], g.DISTRICTS | {""})
            self.assertIn(row["status"], g.STATUSES)
            self.assertEqual(g.hq_city({"city": row["hq"]}), row["hq"])


if __name__ == "__main__":
    unittest.main()
