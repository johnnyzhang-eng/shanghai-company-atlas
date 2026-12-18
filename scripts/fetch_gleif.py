"""Build the Shanghai company sample from public GLEIF LEI records (CC0).

Run with Python 3.11+. --save-pages DIR keeps unfiltered responses outside this
repository for local replay. --replay DIR makes no requests. New Golden Copies
can change the sample, so a mixed or partial batch must never replace the file.
"""
import argparse
import json
import re
import time
from datetime import datetime, timedelta, timezone
from http.client import HTTPSConnection, HTTPException
from pathlib import Path
from tempfile import NamedTemporaryFile
from urllib.parse import urlencode

ROOT = Path(__file__).resolve().parents[1]
HOST = "api.gleif.org"
PAGE_SIZE = 100
MAX_BYTES = 4 * 1024 * 1024
DISTRICTS = frozenset(
    "黄浦区 徐汇区 长宁区 静安区 普陀区 虹口区 杨浦区 闵行区 宝山区 嘉定区 "
    "浦东新区 金山区 松江区 青浦区 奉贤区 崇明区".split()
)
STATUSES = {"ISSUED", "LAPSED", "PENDING_TRANSFER", "PENDING_ARCHIVAL"}
SCOPE = ("GLEIF 上海注册公司样本，限 GENERAL、ACTIVE、法定地址 CN-SH、"
         "中文名称以公司结尾，排除分支机构和资管产品。含已过续期日的 LEI，"
         "不代表全部企业、实际办公地或招聘情况。")


def url(page):
    return f"https://{HOST}/api/v1/lei-records?" + urlencode({
        "filter[entity.legalAddress.country]": "CN",
        "filter[entity.addresses.region]": "CN-SH",
        "filter[entity.category]": "GENERAL",
        "filter[entity.status]": "ACTIVE",
        "sort": "lei", "page[number]": page, "page[size]": PAGE_SIZE,
    })


def valid_lei(value):
    if not re.fullmatch(r"[A-Z0-9]{18}[0-9]{2}", value):
        return False
    digits = "".join(str(int(c, 36)) for c in value)
    return int(digits) % 97 == 1


def district(address):
    # Only explicit district names in the legal address, never the HQ address.
    # The city label sometimes conflicts with the lines or is a default district.
    # It may veto a district, but cannot establish one by itself.
    text = " ".join(address.get("addressLines") or [])
    found = {d for d in DISTRICTS if d in text}
    city = address.get("city") or ""
    if any(d in city and d not in found for d in DISTRICTS):
        return ""
    return found.pop() if len(found) == 1 else ""


def hq_city(address):
    municipalities = {"CN-SH": "上海市", "CN-BJ": "北京市",
                      "CN-TJ": "天津市", "CN-CQ": "重庆市"}
    if address.get("country") == "CN" and address.get("region") in municipalities:
        return municipalities[address["region"]]
    city = (address.get("city") or "").strip()
    if city.casefold() in {"shanghai", "上海", "上海市"}:
        return "上海市"
    # Whitelist city labels. Free-form source fields can contain full addresses.
    if city in {"北京市", "盐城市", "福州市", "杭州市", "无锡市", "苏州市", "海口市",
                "嘉兴市", "淮安市", "金华市", "南京市", "抚州市", "郑州市", "常州市",
                "ST. PETERSBURG", "Copenhagen", "MELBOURNE", "München",
                "LONDON", "ESPOO", "Düsseldorf",
                "Rio de Janeiro", "Kilchberg", "Auburn Hills", "Hong Kong"}:
        return city
    return ""


def english_name(entity):
    # Previous names and machine-generated romanizations are not English aliases.
    for other in entity.get("otherNames") or []:
        value = other["name"].strip()
        if (other["type"] == "ALTERNATIVE_LANGUAGE_LEGAL_NAME"
                and (other.get("language") or "").lower().split("-")[0] == "en"
                and re.search(r"[a-zA-Z]", value) and safe_name(value)):
            return value
    return ""


def safe_name(value):
    return (0 < len(value) <= 200 and value.isprintable()
            and not re.search(r"[<>@]|https?://|www\.|\d{7}|\d+号|[0-9]+室", value, re.I))


def company(record):
    attrs = record["attributes"]
    entity = attrs["entity"]
    legal = entity["legalAddress"]
    name = entity["legalName"]["name"].strip()
    status = attrs["registration"]["status"]
    if (legal.get("country") != "CN" or legal.get("region") != "CN-SH"
            or (legal.get("city") or "").strip().casefold() in {"beijing", "pingjiang"}
            or entity.get("category") != "GENERAL" or entity.get("status") != "ACTIVE"
            or status not in STATUSES or not safe_name(name)
            or not name.endswith("公司") or not re.search("[一-龥]", name[:-2])
            or re.search(r"分公司|支公司|资产管理计划|资管计划|基金产品|理财产品|^称\s", name)):
        return None
    return {"id": record["id"], "name": name, "district": district(legal),
            "en": english_name(entity), "status": status,
            "hq": hq_city(entity.get("headquartersAddress") or {})}


def download(page):
    # https://api.gleif.org/docs limits each user to 60 requests/minute.
    # Fetch sequentially. Wait on every attempt and back off on transient errors.
    for attempt in range(3):
        time.sleep((1.25, 10, 60)[attempt])
        conn = HTTPSConnection(HOST, timeout=90)
        try:
            conn.request("GET", url(page).removeprefix(f"https://{HOST}"),
                         headers={"Accept": "application/json", "User-Agent": "ShanghaiCompanyAtlas/1.0"})
            response = conn.getresponse()
            if response.status != 200:
                if response.status in (502, 503, 504):
                    raise OSError(f"HTTP {response.status}")
                raise ValueError(f"Unexpected HTTP {response.status} on page {page}")
            data = response.read(MAX_BYTES + 1)
            if len(data) > MAX_BYTES:
                raise ValueError("GLEIF response exceeds the limit")
            return data
        except (OSError, HTTPException):
            if attempt == 2:
                raise
        finally:
            conn.close()


def build(read_page):
    rows, last_id = [], ""
    number, pages = 1, 1
    while number <= pages:
        page = read_page(number)
        meta = page["meta"]
        stamp = meta["goldenCopy"]["publishDate"]
        info = meta["pagination"]
        if number == 1:
            total, published = info["total"], stamp
            pages = (total + PAGE_SIZE - 1) // PAGE_SIZE
            if not 1 <= pages <= 100:
                raise ValueError("Unexpected query size")
        start = (number - 1) * PAGE_SIZE
        end = min(start + PAGE_SIZE, total)
        if (published != stamp or page["links"]["first"] != url(1)
                or info["total"] != total or info["lastPage"] != pages
                or info["currentPage"] != number or info["perPage"] != PAGE_SIZE
                or info["from"] != start + 1 or info["to"] != end
                or len(page["data"]) != end - start):
            raise ValueError(f"Wrong query, partial page or changed Golden Copy at page {number}")
        for item in page["data"]:
            lei = item["id"]
            if not valid_lei(lei) or lei <= last_id or lei != item["attributes"]["lei"]:
                raise ValueError(f"Invalid, repeated or unsorted LEI on page {number}")
            last_id = lei
            row = company(item)
            if row:
                rows.append(row)
        number += 1
    if not rows:
        raise ValueError("No qualifying companies")
    local = datetime.fromisoformat(published).astimezone(timezone(timedelta(hours=8)))
    return {"date": local.date().isoformat(), "source": url(1), "scope": SCOPE,
            "publishedUTC": published, "sourceCount": total, "license": "CC0-1.0",
            "terms": "https://www.gleif.org/en/meta/lei-data-terms-of-use",
            "rows": sorted(rows, key=lambda r: (r["name"], r["id"]))}


def main():
    parser = argparse.ArgumentParser(description=__doc__)
    modes = parser.add_mutually_exclusive_group()
    modes.add_argument("--replay", type=Path)
    modes.add_argument("--save-pages", type=Path)
    parser.add_argument("--output", type=Path, default=ROOT / "data" / "shanghai.json")
    args = parser.parse_args()
    if args.save_pages:
        if args.save_pages.resolve().is_relative_to(ROOT):
            parser.error("Keep original pages outside this repository")
        args.save_pages.mkdir(parents=True, exist_ok=True)

    def read_page(number):
        filename = f"page-{number:03}.json"
        if args.replay:
            return json.loads((args.replay / filename).read_bytes())
        raw = download(number)
        page = json.loads(raw)
        if args.save_pages:
            with (args.save_pages / filename).open("xb") as handle:
                handle.write(raw)
        print(f"{number}/{page['meta']['pagination']['lastPage']}", flush=True)
        return page

    sample = build(read_page)
    args.output.parent.mkdir(parents=True, exist_ok=True)
    with NamedTemporaryFile("w", encoding="utf-8", dir=args.output.parent, delete=False) as handle:
        json.dump(sample, handle, ensure_ascii=False, indent=2)
        handle.write("\n")
    Path(handle.name).replace(args.output)
    print(f"{len(sample['rows'])} companies from {sample['sourceCount']} records, {sample['date']}")


if __name__ == "__main__":
    main()
