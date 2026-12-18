"""Public board adapters. All examples are synthetic and all network access is mocked."""
import csv
import io
import json
import tempfile
import unittest
from contextlib import redirect_stderr, redirect_stdout
from pathlib import Path
from unittest.mock import patch

from jobhunter import boards, engine


def lever_job(number):
    return {"id": str(number), "text": "Campus Recruiter",
            "categories": {"location": "上海", "allLocations": ["上海", "杭州"]},
            "hostedUrl": f"https://jobs.demo.example/{number}"}


class BoardTests(unittest.TestCase):
    def setUp(self):
        temporary = tempfile.TemporaryDirectory()
        self.addCleanup(temporary.cleanup)
        self.root = Path(temporary.name)
        self.source = self.root / "input.json"
        self.output = self.root / "private" / "jobs.csv"
        self.https = self.enterContext(patch.object(boards, "HTTPSConnection"))
        self.stderr = self.enterContext(redirect_stderr(io.StringIO()))
        self.enterContext(redirect_stdout(io.StringIO()))

    def run_import(self, provider, payload=None, **kwargs):
        args = ["--provider", provider, "--company-id", "c01",
                "--date", "2026-01-15", "--output", str(self.output)]
        if payload is not None:
            self.source.write_text(json.dumps(payload, ensure_ascii=False), encoding="utf-8")
            args.extend(["--input", str(self.source)])
        for key, value in kwargs.items():
            args.extend(["--" + key, value])
        boards.main(args)
        with self.output.open(encoding="utf-8", newline="") as handle:
            reader = csv.DictReader(handle)
            self.assertEqual(reader.fieldnames,
                             "company_id,title,city,track,min_years,date,url".split(","))
            return list(reader)

    def response(self, body=b'{"jobs":[]}', status=200, **headers):
        response = self.https.return_value.getresponse.return_value
        response.status = status
        response.getheader.side_effect = headers.get
        response.read1.side_effect = io.BytesIO(body).read1

    def test_greenhouse_offline_prospects_formula_and_observation_date(self):
        posting = {"title": "  =1+1", "location": {"name": "上海, China"},
                   "absolute_url": "https://jobs.demo.example/42",
                   "updated_at": "2025-11-01T10:10:00Z"}
        data = {"jobs": [posting, {"internal_job_id": None}], "meta": {"total": 2}}
        rows = self.run_import("greenhouse", data)
        self.assertEqual(rows, [{"company_id": "c01", "title": "'=1+1", "city": "上海, China",
                                 "track": "unknown", "min_years": "", "date": "2026-01-15",
                                 "url": posting["absolute_url"]}])
        self.https.assert_not_called()

    def test_lever_offline_no_title_guess_no_description(self):
        job = lever_job(1)
        job["description"] = "Body not included"
        other = lever_job(2)
        other["categories"]["commitment"] = "Internship"
        rows = self.run_import("lever", [job, other])
        self.assertEqual([r["track"] for r in rows], ["unknown", "intern"])
        self.assertEqual(rows[0]["city"], "上海; 杭州")
        self.assertIn("snapshot", self.stderr.getvalue())
        self.assertNotIn(job["description"], self.output.read_text(encoding="utf-8"))
        self.https.assert_not_called()

    def test_ashby_skips_unlisted_and_uses_job_url(self):
        job = {"title": "工程师", "location": "杭州", "employmentType": "Intern",
               "secondaryLocations": [{"location": "上海"}],
               "jobUrl": "https://jobs.demo.example/1",
               "applyUrl": "https://jobs.demo.example/1/apply"}
        rows = self.run_import("ashby", {"jobs": [job, {"isListed": False}]})
        self.assertEqual(len(rows), 1)
        self.assertEqual(rows[0]["url"], job["jobUrl"])
        self.assertEqual(rows[0]["city"], "杭州; 上海")
        self.assertEqual(rows[0]["track"], "intern")

    def test_refuse_overwrite_before_any_request(self):
        self.run_import("ashby", {"jobs": []})
        original = self.output.read_bytes()
        with self.assertRaises(SystemExit):
            self.run_import("lever", board="sample")
        self.assertEqual(self.output.read_bytes(), original)
        self.https.assert_not_called()

    def test_engine_does_not_promote_campus_recruiter_to_campus_job(self):
        self.run_import("lever", [lever_job(1)])
        folder = self.output.parent
        (folder / "companies.csv").write_text(
            "id,name,domain,industry,city,summary\nc01,示例企业,demo.example,软件,上海,示例\n",
            encoding="utf-8")
        (folder / "evidence.csv").write_text(
            "name,domain,kind,source,date,url,detail\n", encoding="utf-8")
        company = engine.build(folder)["companies"][0]
        self.assertFalse(company["campus"])
        self.assertEqual(company["jobs"][0]["status"], "review")

    def test_bad_input_writes_nothing(self):
        for data in ({"jobs": [], "meta": {"total": 1}}, {"jobs": [], "hasMore": True},
                     {"jobs": ["bad"]}, {"jobs": [{"title": "x", "absolute_url": "invalid"}]},
                     {"jobs": [{"title": "x", "absolute_url": "https://x@jobs.demo.example/"}]}):
            with self.subTest(data=data), self.assertRaises(SystemExit):
                self.run_import("greenhouse", data)
            self.assertFalse(self.output.exists())

    def test_invalid_local_date_and_size_limit(self):
        with self.assertRaises(SystemExit):
            self.run_import("lever", [], date="2026-02-29")
        with patch.object(boards, "MAX_BYTES", 1), self.assertRaises(SystemExit):
            self.run_import("lever", [])
        self.assertFalse(self.output.exists())

    def test_board_slug_and_source_required(self):
        for args in ({}, {"board": "../sample"}, {"board": "https://jobs.demo.example"},
                     {"board": "site?skip=10"}, {"board": "sample", "input": "input.json"}):
            with self.subTest(args=args), self.assertRaises(SystemExit):
                self.run_import("lever", **args)
        self.https.assert_not_called()

    def test_single_board_get_only(self):
        self.response()
        self.assertEqual(self.run_import("greenhouse", board="sample"), [])
        self.https.assert_called_once_with("boards-api.greenhouse.io", timeout=boards.TIMEOUT)
        request = self.https.return_value.request
        self.assertEqual(request.call_args.args, ("GET", "/v1/boards/sample/jobs"))
        self.assertEqual(set(request.call_args.kwargs["headers"]), {"Accept", "User-Agent"})
        self.https.return_value.close.assert_called_once()

    def test_redirect_partial_and_excess_size_rejected(self):
        cases = [(302, {"Location": "https://other.example/"}), (206, {}),
                 (200, {"Content-Length": "999999999"}), (200, {"Content-Length": "300"}),
                 (200, {"Link": '<https://jobs.demo.example/2>; rel="next"'})]
        for status, headers in cases:
            self.response(status=status, **headers)
            with self.subTest(status=status, headers=headers), self.assertRaises(SystemExit):
                self.run_import("ashby", board="sample")
            self.assertFalse(self.output.exists())
        self.assertEqual(self.https.call_count, len(cases))

    def test_stream_size_and_deadline(self):
        self.response()
        with patch.object(boards, "MAX_BYTES", 2), self.assertRaises(SystemExit):
            self.run_import("ashby", board="sample")
        with patch.object(boards, "TIME_BUDGET", 0), self.assertRaises(SystemExit):
            self.run_import("ashby", board="sample")
        self.assertFalse(self.output.exists())

    def test_lever_follows_even_short_pages_until_empty(self):
        pages = [json.dumps([lever_job(n)]).encode() for n in (1, 2)] + [b"[]"]
        with patch.object(boards, "_get", side_effect=pages) as get:
            rows = self.run_import("lever", board="sample")
        self.assertEqual(len(rows), 2)
        for offset, call in enumerate(get.call_args_list):
            self.assertEqual(call.args[0], "api.lever.co")
            self.assertIn(f"skip={offset}&", call.args[1])

    def test_lever_repeated_or_unfinished_page_never_exports_subset(self):
        page = json.dumps([lever_job(1)]).encode()
        with patch.object(boards, "_get", return_value=page), self.assertRaises(SystemExit):
            self.run_import("lever", board="sample")
        with patch.object(boards, "MAX_PAGES", 1), patch.object(boards, "_get", return_value=page):
            with self.assertRaises(SystemExit):
                self.run_import("lever", board="sample")
        self.assertFalse(self.output.exists())
