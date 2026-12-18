"""Import a single public job board or a saved JSON response into a new jobs CSV.

Only the public listing APIs are queried. Posting links are data, never requests.
"""
import argparse
import csv
import json
import re
import sys
import time
import unicodedata
from datetime import date
from http.client import HTTPException, HTTPSConnection
from pathlib import Path

from .engine import HEADERS, _url_key

FIELDS = HEADERS["jobs.csv"]
ENDPOINTS = {
    "greenhouse": ("boards-api.greenhouse.io", "/v1/boards/{board}/jobs"),
    "lever": ("api.lever.co", "/v0/postings/{board}"),
    "ashby": ("api.ashbyhq.com", "/posting-api/job-board/{board}"),
}
MAX_BYTES = 24 * 1024 * 1024
MAX_PAGES = 50
PAGE_SIZE = 100
TIMEOUT = 10
TIME_BUDGET = 120
IDENTIFIER = re.compile(r"[A-Za-z0-9][A-Za-z0-9._-]{0,127}")


def _get(host, path, budget, deadline):
    """Use direct HTTPS GET only. http.client never follows redirects."""
    if time.monotonic() >= deadline:
        raise TimeoutError("Board download exceeded its time budget")
    conn = HTTPSConnection(host, timeout=TIMEOUT)
    try:
        conn.request("GET", path, headers={"Accept": "application/json",
                                           "User-Agent": "ShanghaiCompanyAtlas/1.0"})
        response = conn.getresponse()
        if response.status != 200:
            raise ValueError(f"Unexpected HTTP {response.status} from {host}")
        if response.getheader("Content-Range") or re.search(
            r'rel\s*=\s*"?next\b', response.getheader("Link", ""), re.I
        ):
            raise ValueError("Unexpected partial response or next-page link")
        size = response.getheader("Content-Length")
        if size is not None and int(size) > budget:
            raise ValueError("Board exceeds the byte limit")
        data = bytearray()
        while True:
            chunk = response.read1(min(65536, budget + 1 - len(data)))
            if time.monotonic() >= deadline:
                raise TimeoutError("Board download exceeded its time budget")
            if not chunk:
                break
            data.extend(chunk)
            if len(data) > budget:
                raise ValueError("Board exceeds the byte limit")
        if size is not None and len(data) != int(size):
            raise ValueError("Truncated board response")
        return data
    finally:
        conn.close()


def _jobs(provider, data):
    payload = json.loads(data.decode("utf-8-sig"))
    if provider == "lever":
        jobs = payload
    else:
        if not isinstance(payload, dict):
            raise ValueError("Expected a JSON object with jobs")
        jobs = payload.get("jobs")
        meta = payload.get("meta", {})
        if not isinstance(meta, dict):
            raise ValueError("Invalid board metadata")
        for info in (payload, meta):
            if any(info.get(key) for key in ("next", "nextPage", "hasMore", "nextCursor")):
                raise ValueError("Board contains more pages")
            if "total" in info and (type(info["total"]) is not int
                                    or not isinstance(jobs, list) or info["total"] != len(jobs)):
                raise ValueError("Board total does not match the provided jobs")
    if not isinstance(jobs, list) or not all(isinstance(job, dict) for job in jobs):
        raise ValueError("Expected an array of job objects")
    return jobs


def download(provider, board):
    if not IDENTIFIER.fullmatch(board):
        raise ValueError("Supply one board slug, not a URL or path")
    host, template = ENDPOINTS[provider]
    path = template.format(board=board)
    deadline = time.monotonic() + TIME_BUDGET
    if provider != "lever":
        return _jobs(provider, _get(host, path, MAX_BYTES, deadline))

    # Lever offers skip/limit but no total. Probe to an empty page even if a
    # server imposes a smaller limit. Refuse overlapping pages or partial runs.
    budget, jobs, seen = MAX_BYTES, [], set()
    for _ in range(MAX_PAGES):
        page = f"{path}?mode=json&skip={len(jobs)}&limit={PAGE_SIZE}"
        raw = _get(host, page, budget, deadline)
        budget -= len(raw)
        batch = _jobs(provider, raw)
        if not batch:
            return jobs
        for job in batch:
            key = job.get("id") or job.get("hostedUrl")
            if not isinstance(key, str) or not key or key in seen:
                raise ValueError("Missing or repeated Lever posting ID across pages")
            seen.add(key)
        jobs.extend(batch)
    raise ValueError("Lever pagination limit reached without an empty page")


def _text(value):
    if value is None:
        return ""
    if not isinstance(value, str) or re.search(r"[\x00-\x08\x0b\x0c\x0e-\x1f\x7f\ud800-\udfff]", value):
        raise ValueError("Invalid text in posting")
    text = " ".join(value.split())
    # Guard spreadsheet consumers, including forms such as full-width '='.
    if unicodedata.normalize("NFKC", text).lstrip("\ufeff ")[:1] in ("=", "+", "-", "@"):
        return "'" + text
    return text


def _locations(primary, others):
    if others is None:
        others = []
    if not isinstance(others, list):
        raise ValueError("Invalid additional locations")
    places = [_text(value) for value in [primary, *others]]
    return "; ".join(dict.fromkeys(filter(None, places)))


def _rows(provider, jobs, company_id, observed):
    for job in jobs:
        track = "unknown"
        if provider == "greenhouse":
            if "internal_job_id" in job and job["internal_job_id"] is None:
                continue  # Prospect pool, not a specific opening.
            location = job.get("location") or {}
            if not isinstance(location, dict):
                raise ValueError("Invalid Greenhouse location")
            city = _text(location.get("name"))
            title, url = job.get("title"), job.get("absolute_url")
        elif provider == "lever":
            category = job.get("categories") or {}
            if not isinstance(category, dict):
                raise ValueError("Invalid Lever categories")
            city = _locations(category.get("location"), category.get("allLocations"))
            title, url = job.get("text"), job.get("hostedUrl")
            if _text(category.get("commitment")).casefold() in {"intern", "internship"}:
                track = "intern"
        else:
            if job.get("isListed", True) is not True:
                continue  # Omit direct-link-only postings.
            extra = job.get("secondaryLocations") or []
            if not isinstance(extra, list) or not all(isinstance(x, dict) for x in extra):
                raise ValueError("Invalid Ashby secondary locations")
            city = _locations(job.get("location"), [x.get("location") for x in extra])
            title, url = job.get("title"), job.get("jobUrl")
            if job.get("employmentType") == "Intern":
                track = "intern"

        title = _text(title)
        if not title or not isinstance(url, str) or re.search(r"[\ud800-\udfff]", url):
            raise ValueError("Missing title or invalid posting URL")
        if _url_key(url, "posting")[0] != "https":
            raise ValueError("Posting URL must use HTTPS without credentials")
        # Titles, e.g. "Campus Recruiter", cannot establish applicant eligibility.
        yield (company_id, title, city, track, "", observed, url)


def main(argv=None):
    parser = argparse.ArgumentParser(description=__doc__)
    parser.add_argument("--provider", choices=ENDPOINTS, required=True)
    source = parser.add_mutually_exclusive_group(required=True)
    source.add_argument("--board", help="Public board slug (Lever global region)")
    source.add_argument("--input", type=Path, help="Saved JSON response, read offline")
    parser.add_argument("--company-id", required=True, help="ID from your company table")
    parser.add_argument("--date", default=date.today().isoformat(), help="Observation date YYYY-MM-DD")
    parser.add_argument("--output", required=True, type=Path, help="New UTF-8 CSV path")
    args = parser.parse_args(argv)
    try:
        if not IDENTIFIER.fullmatch(args.company_id):
            raise ValueError("Invalid company ID")
        if date.fromisoformat(args.date).isoformat() != args.date:
            raise ValueError("Use YYYY-MM-DD for the observation date")
        if args.output.exists() or args.output.is_symlink():
            raise ValueError("Output already exists. Choose a new file")
        if args.input is not None:
            if not args.input.is_file():
                raise ValueError("Input must be a regular JSON file")
            with args.input.open("rb") as handle:
                data = handle.read(MAX_BYTES + 1)
            if len(data) > MAX_BYTES:
                raise ValueError("Input exceeds the byte limit")
            jobs = _jobs(args.provider, data)
            print("Offline snapshot only. Check that all pages were saved.", file=sys.stderr)
        else:
            jobs = download(args.provider, args.board)
        rows = list(_rows(args.provider, jobs, args.company_id, args.date))
        args.output.parent.mkdir(parents=True, exist_ok=True)
        with args.output.open("x", encoding="utf-8", newline="") as handle:
            writer = csv.writer(handle)
            writer.writerow(FIELDS)
            writer.writerows(rows)
    except (ValueError, OSError, HTTPException, RecursionError) as exc:
        parser.error(str(exc))
    print(f"Imported {len(rows)} postings. Skipped {len(jobs) - len(rows)} unlisted/prospect entries.")


if __name__ == "__main__":
    main()
