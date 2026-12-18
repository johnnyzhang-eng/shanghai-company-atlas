"""Synthetic fixtures for the independent ranking and time-budget comparisons."""
import io
import itertools
import json
import tempfile
import unittest
from contextlib import redirect_stderr, redirect_stdout
from pathlib import Path

from jobhunter import evaluate


class EvaluationTests(unittest.TestCase):
    def test_fixed_slots_and_shared_postings(self):
        report = evaluate.compare("top10", evaluate.DEMO_RANKING)
        self.assertEqual(report["distinct_jobs"], 5)
        self.assertEqual(report["shared"], {"useful": 1, "unsuitable": 0, "pending": 1})
        self.assertEqual(report["A"]["useful_per_10"], 0.1)
        self.assertEqual(report["B"]["useful_per_10"], 0.2)
        self.assertEqual(report["B"]["useful_share_of_listed"], 0.5)
        self.assertEqual(report["A"]["empty"], 7)
        self.assertEqual(report["B"]["empty"], 6)
        self.assertEqual(report["possible_delta_if_resolved"], [0, 1])
        self.assertIsNone(report["lead_despite_pending"])
        self.assertEqual(report, evaluate.compare("top10", reversed(evaluate.DEMO_RANKING)))

    def test_same_jobs_different_order_no_lift(self):
        rows = [["r1", "1", "2", "useful"], ["r2", "2", "1", "pending"]]
        report = evaluate.compare("top10", rows)
        self.assertEqual(report["distinct_jobs"], 2)
        self.assertEqual(report["useful_delta_B_minus_A"], 0)
        self.assertEqual(report["possible_delta_if_resolved"], [0, 0])
        self.assertIsNone(report["lead_despite_pending"])

    def test_interval_matches_every_resolution_of_the_unknown_labels(self):
        pending = [("p1", "1", ""), ("p2", "2", ""), ("p3", "", "1"), ("p4", "3", "2")]
        fixed = [("r", "", "3", "useful")]
        initial = evaluate.compare("top10", fixed + [(*r, "pending") for r in pending])
        possible = []
        for labels in itertools.product(("useful", "unsuitable"), repeat=len(pending)):
            rows = fixed + [(*r, v) for r, v in zip(pending, labels)]
            possible.append(sum((bool(b) - bool(a)) for _, a, b, v in rows if v == "useful"))
        self.assertEqual(initial["possible_delta_if_resolved"], [min(possible), max(possible)])

    def test_empty_route_has_no_listed_fraction(self):
        report = evaluate.compare("top10", [["r", "10", "", "useful"]])
        self.assertEqual(report["lead_despite_pending"], "A")
        self.assertEqual(report["B"]["empty"], 10)
        self.assertIsNone(report["B"]["useful_share_of_listed"])

    def test_reject_duplicate_ranks_duplicate_ids_and_invalid_observations(self):
        valid = ["r", "1", "", "useful"]
        for bad in ([valid, valid], [valid, ["s", "1", "", "pending"]], [],
                    [["s", "", "", "useful"]], [["s", "11", "", "useful"]],
                    [["s", "0", "", "useful"]], [["", "1", "", "useful"]],
                    [["s", "1", "", ""]], [["s", "1", "", "useful", "extra"]]):
            with self.subTest(rows=bad), self.assertRaises(ValueError):
                evaluate.compare("top10", bad)

    def test_equal_time_counts_all_distinct_jobs_without_a_top_ten_cap(self):
        rows = [(f"s{i}", "0", "1", "useful") for i in range(12)]
        rows.append(("s", "1", "1", "useful"))
        report = evaluate.compare("timed", rows, 15, 15)
        self.assertEqual(report["distinct_jobs"], 13)
        self.assertEqual(report["A"]["useful_per_person_hour"], 4)
        self.assertEqual(report["B"]["useful_per_person_hour"], 52)
        self.assertEqual(report["lead_despite_pending"], "B")

    def test_timing_requires_equal_positive_budgets_and_valid_flags(self):
        for a, b in [(0, 0), (1, 2), (-1, -1), (None, None)]:
            with self.subTest(a=a, b=b), self.assertRaises(ValueError):
                evaluate.compare("timed", evaluate.DEMO_SEARCH, a, b)
        for a, b in [("0", "0"), ("1", ""), ("2", "1")]:
            with self.subTest(a=a, b=b), self.assertRaises(ValueError):
                evaluate.compare("timed", [["s", a, b, "pending"]], 30, 30)

    def test_cli_matches_demo_from_bom_csv(self):
        demo = io.StringIO()
        with redirect_stdout(demo):
            evaluate.main(["demo"])
        data = json.loads(demo.getvalue())
        self.assertTrue(data["synthetic_only"])
        for mode, rows, flags in (("top10", evaluate.DEMO_RANKING, []),
                                  ("timed", evaluate.DEMO_SEARCH,
                                   ["--minutes-a", "30", "--minutes-b", "30"])):
            with tempfile.TemporaryDirectory() as folder, redirect_stdout(io.StringIO()) as out:
                path = Path(folder) / "example.csv"
                table = [evaluate.HEADERS[mode], *rows]
                path.write_text("\n".join(",".join(row) for row in table), encoding="utf-8-sig")
                evaluate.main([mode, str(path), *flags])
                self.assertEqual(json.loads(out.getvalue()), data[mode])

    def test_reject_using_discovery_sheet_as_rankings(self):
        with tempfile.TemporaryDirectory() as folder, redirect_stderr(io.StringIO()):
            path = Path(folder) / "unrelated.csv"
            path.write_text("job_id,found_a,found_b,verdict\nr,1,1,useful", encoding="utf-8")
            with self.assertRaises(SystemExit):
                evaluate.main(["top10", str(path)])
