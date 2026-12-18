"""Aggregate a frozen directory snapshot into aggregated flow counts.

Usage: python3 scripts/aggregate.py --db snapshot.sqlite3 --campus campus.csv
       --foreign signals.csv --fortune reviewed.tsv --out flow.json

The private inputs are not distributed. tests/test_aggregate.py builds a miniature
snapshot with the required columns. One output cell counts directory records with
the same vector of index rows, number of distinct websites and evidence flags.
"""

import argparse
import csv
import json
import re
import sqlite3
from collections import Counter
from contextlib import closing
from itertools import groupby
from operator import itemgetter
from pathlib import Path
from urllib.parse import urlsplit

GROUPS = [
    "科技、产业与商务公示", "登记、监管与开放数据", "区级政务与公共服务",
    "年报与市场披露", "全球法人编码 LEI", "行业、招聘等公开来源",
]
TAGS = [
    "校招与管培", "外资与跨境线索", "境外并表母公司", "科技型中小企业入库",
    "科技项目立项", "企业招聘系统在列", "校招活动与日程", "世界500强关联",
]
SCIENCE = {
    "stcsm.sh.gov.cn", "kjgl.stcsm.sh.gov.cn", "sheitc.sh.gov.cn",
    "sww.sh.gov.cn", "rczs.sww.sh.gov.cn", "sipa.sh.gov.cn",
}
REGISTRY = {
    "sthj.sh.gov.cn", "shanghai.chinatax.gov.cn", "data.sh.gov.cn", "scjgj.sh.gov.cn",
    "fw.scjgj.sh.gov.cn", "permit.mee.gov.cn", "mee.gov.cn", "samr.gov.cn",
    "cac.gov.cn", "nppa.gov.cn", "gaj.sh.gov.cn", "fgj.sh.gov.cn",
}
DISCLOSURE = ("cninfo.com.cn", "sse.com.cn", "szse.cn", "hkexnews.hk", "sec.gov")

# Only approved public announcement pages may leave the snapshot. Never emit
# arbitrary URLs, attachment names, raw titles, or query strings from source data.
NOTICES = [
    ("20240529", 1424377), ("20240612", 1424674), ("20240621", 1424842),
    ("20240705", 1425203), ("20240724", 1426669), ("20240807", 1426951),
    ("20240827", 1427366), ("20240912", 1427686), ("20240926", 1427912),
    ("20241012", 1428125), ("20241031", 1428576), ("20241113", 1428858),
    ("20241129", 1429123), ("20241218", 1429508), ("20250103", 1429756),
    ("20250117", 1430026),
]
BATCH = {
    f"https://rsj.sh.gov.cn/tgsgg_17341/{day}/t0035_{page}.html": (i, day)
    for i, (day, page) in enumerate(NOTICES, start=1)
}


def source_group(host):
    if host in SCIENCE:
        return 0
    if host in REGISTRY:
        return 1
    if host == "gov.cn" or host.endswith(".gov.cn"):
        return 2
    if host in {"bse.cn", "hkex.com.hk"} or any(
            host == d or host.endswith("." + d) for d in DISCLOSURE):
        return 3
    if host == "gleif.org" or host.endswith(".gleif.org"):
        return 4
    return 5


def validate(condition, message):
    if not condition:
        raise ValueError(message)


def signal_csv(path, key, field, mapping, positives, negatives, *, prefix=False):
    """Require an exact one-to-one match to the expected input frame."""
    seen, tagged = set(), set()
    with path.open(encoding="utf-8-sig", newline="") as stream:
        rows = csv.DictReader(stream, strict=True)
        validate({key, field} <= set(rows.fieldnames or []), "Missing signal columns")
        for row in rows:
            ident, flag = row[key], row[field]
            validate(ident in mapping and ident not in seen, "Unknown or repeated signal key")
            validate(flag is not None, "Missing signal value")
            seen.add(ident)
            if prefix:
                flag = flag[:1]
            validate(flag in positives or flag in negatives, "Unknown signal category")
            if flag in positives:
                tagged.add(mapping[ident])
    validate(len(seen) == len(mapping), "Incomplete signal snapshot")
    return tagged


def reviewed_links(db, fortune):
    """Replay manually reviewed direct and parent links. No fuzzy name matching."""
    names = set()
    with fortune.open(encoding="utf-8-sig", newline="") as stream:
        for row in csv.reader(stream, delimiter="\t", strict=True):
            validate(len(row) >= 3 and row[0] in {"榜单主体", "并表母公司"}
                     and row[1].isdigit() and 1 <= int(row[1]) <= 500 and row[2],
                     "Invalid reviewed ranking link")
            names.add(row[2])
    result = {}
    for ident, name in db.execute("SELECT id, company_name FROM company_view"):
        if name in names:
            validate(name not in result, "Ambiguous reviewed name")
            result[name] = ident
    validate(len(result) == len(names), "Unmatched reviewed name")
    return set(result.values())


def signals(db, campus, foreign, fortune):
    members = {}
    ids = {}
    for ident, uid in db.execute("SELECT id, u_id FROM company_view"):
        validate(ident and ident not in ids, "Expected unique directory IDs")
        ids[ident] = ident
        if uid:
            validate(uid not in members, "Repeated prior-frame ID")
            members[uid] = ident
    school = signal_csv(campus, "uid", "campus", members, {"是"}, {"", "否"})
    cross_border = signal_csv(foreign, "编号", "外资", ids,
                              set("ABCDEHIRX"), {"U"}, prefix=True)
    activities, technology, projects, ats, parents = set(), set(), set(), set(), set()
    destination = {"校招历史": activities, "校招日程": activities,
                   "科技型中小企业入库": technology, "科技型中小企业立项项目题名": projects}
    for ident, field in db.execute("""
        SELECT c.id, f.field FROM field_evidence f JOIN company_view c USING(k)
        WHERE f.url LIKE 'https://%' OR f.url LIKE 'http://%'
    """):
        if field in destination:
            destination[field].add(ident)
    for ident, in db.execute("""
        SELECT c.id FROM jobs j JOIN company_view c USING(k)
        WHERE j.channel='企业招聘系统在列' AND (j.url LIKE 'https://%' OR j.url LIKE 'http://%')
    """):
        ats.add(ident)
    for ident, value in db.execute("""
        SELECT c.id, f.value FROM nature_evidence f JOIN company_view c USING(k)
        WHERE f.tag='groupout' AND f.url LIKE 'https://api.gleif.org/api/v1/lei-records/%'
    """):
        match = re.fullmatch(r"(?:直接|最终)并表母公司 .+ 的总部地址地区为.+（([A-Z]{2})）", value or "")
        if match and match[1] not in {"CN", "HK", "MO", "TW"}:
            parents.add(ident)
    return set(ids), [school | activities, cross_border, parents, technology, projects,
                      ats, activities, reviewed_links(db, fortune)]


def details(unlinked):
    rows = []
    for (group, notice), count in sorted(unlinked.items()):
        row = {"source": group, "label": GROUPS[group], "n": count}
        if notice:
            batch, day = BATCH[notice]
            label = f"第 {batch} 批 · {day[:4]}.{day[4:6]}.{day[6:]}"
            row.update(year=int(day[:4]), label=label, sourceUrl=notice)
        rows.append(row)
    return rows


def aggregate(db, campus, foreign, fortune):
    """Take a read-only SQLite connection and three private input paths."""
    validate(db.execute("SELECT COUNT(*) = COUNT(DISTINCT k) FROM company_view").fetchone()[0],
             "Directory keys must be unique before joining rows")
    documents = {}
    for doc, url in db.execute("SELECT doc, url FROM d04"):
        validate(doc is not None and doc not in documents, "Document keys must be unique")
        if (url or "").lower().startswith(("http://", "https://")):
            host = (urlsplit(url).hostname or "").removeprefix("www.")
            validate(host, "Invalid document host")
            documents[doc] = (source_group(host), host, url if url in BATCH else "")
        else:
            documents[doc] = None

    unseen, flags = signals(db, campus, foreign, fortune)
    histogram = Counter()
    outside = [0] * len(GROUPS)
    unlinked = Counter()

    def record(ident, counts, hosts):
        bits = tuple(int(ident in tag) for tag in flags)
        histogram[tuple(counts), hosts, bits] += 1

    # Ordering allows us to discard a record's website set immediately. Each
    # index row counts once, even if the same website appears in multiple files.
    cursor = db.execute("""
        SELECT c.id, o.doc FROM o04 o LEFT JOIN company_view c ON c.k = o.norm
        ORDER BY c.id
    """)
    for ident, rows in groupby(cursor, key=itemgetter(0)):
        counts, hosts = [0] * len(GROUPS), set()
        for _, doc in rows:
            validate(doc in documents, "Index row has no document")
            if documents[doc] is None:
                continue
            group, host, notice = documents[doc]
            if ident is None:
                outside[group] += 1
                unlinked[group, notice] += 1
            else:
                counts[group] += 1
                hosts.add(host)
        if hosts:
            record(ident, counts, len(hosts))
            unseen.remove(ident)
    for ident in unseen:
        record(ident, [0] * len(GROUPS), 0)

    cells = [{"r": list(r), "h": h, "t": list(t), "n": n}
             for (r, h, t), n in sorted(histogram.items())]
    return {"groups": GROUPS, "tags": TAGS, "cells": cells, "outside": outside,
            "outsideDetail": details(unlinked)}


def main():
    parser = argparse.ArgumentParser(description=__doc__)
    for arg in ("db", "campus", "foreign", "fortune", "out"):
        parser.add_argument("--" + arg, type=Path, required=True)
    args = parser.parse_args()
    try:
        with closing(sqlite3.connect(args.db.resolve().as_uri() + "?mode=ro", uri=True)) as db:
            db.execute("PRAGMA trusted_schema=OFF")
            db.execute("PRAGMA query_only=ON")
            db.execute("BEGIN")
            result = aggregate(db, args.campus, args.foreign, args.fortune)
        with args.out.open("x", encoding="utf-8") as stream:
            json.dump(result, stream, ensure_ascii=False, separators=(",", ":"))
            stream.write("\n")
    except (ValueError, OSError, csv.Error, sqlite3.Error):
        parser.error("Check the snapshot schema, unique join keys, complete labels and unused output path.")


if __name__ == "__main__":
    main()
