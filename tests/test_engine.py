"""Acceptance cases for company-first matching and job eligibility."""

import csv
import tempfile
import unittest
from pathlib import Path

from jobhunter.engine import build


COMPANIES = ["id", "name", "domain", "industry", "city", "summary"]
EVIDENCE = ["name", "domain", "kind", "source", "date", "url", "detail"]
JOBS = ["company_id", "title", "city", "track", "min_years", "date", "url"]


def observation(name="", domain="", kind="team"):
    return [name, domain, kind, "名录", "2026-01-02", "https://list.example/1", "第一行\n第二行"]


def job(path="1", city="上海", track="campus", years="0", company="A", day="2026-01-03"):
    return [company, "Junior", city, track, years, day, "https://jobs.example/" + path]


class BuildTests(unittest.TestCase):
    def setUp(self):
        tmp = tempfile.TemporaryDirectory()
        self.addCleanup(tmp.cleanup)
        self.folder = Path(tmp.name)
        self.write(COMPANIES, ["A", "Sample（上海）", "a.example", "软件", "上海", ""],
                   ["B", "Bridge", "b.example", "", "北京", ""])
        self.write(EVIDENCE)
        self.write(JOBS)

    def write(self, header, *rows):
        name = {COMPANIES[0]: "companies", EVIDENCE[0]: "evidence", JOBS[0]: "jobs"}[header[0]]
        with (self.folder / f"{name}.csv").open("w", encoding="utf-8-sig", newline="") as stream:
            csv.writer(stream).writerows([header, *rows])

    def test_companies_without_jobs_survive_and_evidence_keeps_physical_lines(self):
        self.write(EVIDENCE, observation(" sample ( 上海 ) ", "A.EXAMPLE."),
                   observation(domain="b.example", kind="campus"), observation("BRIDGE"))
        a, b = build(self.folder)["companies"]
        self.assertEqual(a["jobs"], [])
        self.assertFalse(a["campus"])
        self.assertEqual(a["evidence"][0]["line"], 2)
        self.assertEqual([r["line"] for r in b["evidence"]], [4, 6])
        self.assertTrue(b["campus"])
        self.assertIn("域名", b["evidence"][0]["match"])

    def test_conflicting_or_unresolved_identity_cannot_grant_campus_status(self):
        self.write(EVIDENCE, observation("Bridge", "a.example", "campus"),
                   observation("Unknown", "b.example"), observation("Bridge", "unknown.example"),
                   observation("Bridge 分公司"))
        result = build(self.folder)
        self.assertEqual(len(result["unmatched"]), 4)
        self.assertEqual(result["stats"]["evidence_rows"], 4)
        for company in result["companies"]:
            self.assertFalse(company["evidence"])
            self.assertFalse(company["campus"])

    def test_same_name_or_shared_domain_always_needs_review(self):
        self.write(COMPANIES, ["a", "River", "group.example", "", "", ""],
                   ["b", "Harbor", "group.example", "", "", ""],
                   ["c", "river", "c.example", "", "", ""])
        self.write(EVIDENCE, observation("River"), observation(domain="group.example"),
                   observation("Harbor", "group.example"), observation("River", "c.example"))
        self.assertEqual(len(build(self.folder)["unmatched"]), 4)

    def test_only_explicit_campus_and_experience_and_location_can_pass(self):
        self.write(JOBS, job("a", "Shanghai, China", years="2"), job("b", "上海市"),
                   job("c", "北京"), job("d", ""), job("e", years=""),
                   job("f", years="3"), job("g", track="intern"), job("h", track="general"),
                   job("i", track="unknown"), job("j", "Remote"), job("k", "上海、杭州"),
                   job("l", "北京", track="unknown", years=""), job("m", "NotShanghai"))
        result = build(self.folder)
        jobs = result["companies"][0]["jobs"]
        self.assertEqual([j["status"] for j in jobs],
                         ["pass", "pass", "fail", "review", "review", "fail", "review",
                          "review", "review", "review", "pass", "fail", "fail"])
        self.assertEqual(jobs[0]["min_years"], "2")
        self.assertEqual(len(jobs[0]["reasons"]), 3)
        self.assertTrue(result["companies"][0]["campus"])
        selected = build(self.folder, city="Beijing", max_years=0)["companies"][0]["jobs"]
        self.assertEqual(selected[2]["status"], "pass")
        self.assertEqual(build(self.folder, max_years=1)["companies"][0]["jobs"][0]["status"], "fail")

    def test_general_opening_does_not_make_a_company_a_campus_recruiter(self):
        self.write(JOBS, job(track="general"), job("2", track="intern"), job("3", track="unknown"))
        self.assertFalse(build(self.folder)["companies"][0]["campus"])

    def test_districts_and_hybrid_labels_keep_explicit_city(self):
        cities = ["上海市浦东新区", "上海·徐汇区", "上海市-静安区", "Shanghai - Hybrid",
                  "SHANGHAI – On-site", "杭州; 上海市长宁区", "上海（混合办公）"]
        self.write(JOBS, *[job(str(i), city) for i, city in enumerate(cities)])
        rows = build(self.folder, city="Shanghai")["companies"][0]["jobs"]
        self.assertEqual([r["status"] for r in rows], ["pass"] * len(cities))

    def test_ambiguous_remote_and_unrecognized_text_do_not_exclude_jobs(self):
        cities = ["Remote - China", "深圳；全国远程", "Shanghai (Remote)", "华东地区",
                  "上海路", "浦东新区", "待核", "China - APAC", "上海或其他城市待定"]
        self.write(JOBS, *[job(str(i), city) for i, city in enumerate(cities)])
        rows = build(self.folder)["companies"][0]["jobs"]
        self.assertEqual([r["status"] for r in rows], ["review"] * len(cities))

    def test_explicit_exclusions_and_known_other_cities_still_fail(self):
        cities = ["非上海", "全国（上海除外）", "Not Shanghai", "China (excluding Shanghai)",
                  "北京、深圳", "北京市朝阳区", "Beijing - Hybrid", "Hangzhou, China"]
        self.write(JOBS, *[job(str(i), city) for i, city in enumerate(cities)])
        rows = build(self.folder)["companies"][0]["jobs"]
        self.assertEqual([r["status"] for r in rows], ["fail"] * len(cities))

    def test_dedup_keeps_latest_record_and_distinct_listing_ids_routes_and_companies(self):
        self.write(JOBS, job("?id=1&utm_source=a"), job("?gh_src=test&id=1", day="2026-01-04"),
                   job("?id=1"), job("?id=2"), job("?id=1", company="B"),
                   job("#/openings/1"), job("#/openings/2"))
        result = build(self.folder)
        self.assertEqual(result["stats"], {"evidence_rows": 0, "job_rows": 7, "duplicates": 2})
        a, b = result["companies"]
        self.assertEqual(len(a["jobs"]), 4)
        self.assertEqual(len(b["jobs"]), 1)
        self.assertEqual(a["jobs"][0]["line"], 3)
        self.assertEqual(a["jobs"][0]["date"], "2026-01-04")
        self.assertTrue(a["jobs"][0]["url"].endswith("?gh_src=test&id=1"))

    def test_conflicting_same_url_fails_with_both_line_numbers(self):
        self.write(JOBS, job(), job("1?utm_campaign=event", years="4"))
        with self.assertRaisesRegex(ValueError, r"jobs\.csv:3: .*2"):
            build(self.folder)

    def test_invalid_job_never_echoes_values(self):
        for index, value in [(0, "MISSING"), (1, ""), (3, "unrecognized"), (4, "-1"),
                             (4, "1.5"), (5, "2026-02-29"), (5, "20260102"),
                             (6, "javascript:void(0)"), (6, "https://account@example.org/1"),
                             (6, "http://job.example:65536/"), (6, "https://x.example\\evil"),
                             (6, "https://foo..example"), (6, "https://[bad.example/x")]:
            with self.subTest(index=index, value=value):
                row = job()
                row[index] = value
                self.write(JOBS, row)
                with self.assertRaisesRegex(ValueError, r"jobs\.csv:2:") as ctx:
                    build(self.folder)
                if value:
                    self.assertNotIn(value, str(ctx.exception))

    def test_invalid_evidence(self):
        for row in [observation(), observation("Bridge", kind="ats"),
                    observation(domain="https://b.example")]:
            self.write(EVIDENCE, row)
            with self.assertRaisesRegex(ValueError, r"evidence\.csv:2:"):
                build(self.folder)

    def test_required_file_invalid_encoding_and_bad_csv(self):
        path = self.folder / "jobs.csv"
        path.unlink()
        with self.assertRaisesRegex(ValueError, r"jobs\.csv:1:"):
            build(self.folder)
        for body in [b"\xff,,,,,,", b'"unfinished', b"one,two"]:
            path.write_bytes((",".join(JOBS) + "\n").encode() + body)
            with self.assertRaisesRegex(ValueError, r"jobs\.csv:2:"):
                build(self.folder)
        path.write_text("different,header\n", encoding="utf-8")
        with self.assertRaisesRegex(ValueError, r"jobs\.csv:1:"):
            build(self.folder)

    def test_duplicate_company_id_and_invalid_filters(self):
        self.write(COMPANIES, ["a", "One", "", "", "", ""], ["a", "Two", "", "", "", ""])
        with self.assertRaisesRegex(ValueError, r"companies\.csv:3:"):
            build(self.folder)
        with self.assertRaisesRegex(ValueError, "城市"):
            build(self.folder, city=" ")
        with self.assertRaisesRegex(ValueError, "年限"):
            build(self.folder, max_years=-1)
