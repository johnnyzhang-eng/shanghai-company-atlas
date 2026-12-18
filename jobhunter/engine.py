"""Build a company directory and a separately reviewable set of job leads."""

import csv
import re
import unicodedata
from collections import defaultdict
from datetime import date
from pathlib import Path
from urllib.parse import unquote_plus, urlsplit

HEADERS = {
    "companies.csv": ("id", "name", "domain", "industry", "city", "summary"),
    "evidence.csv": ("name", "domain", "kind", "source", "date", "url", "detail"),
    "jobs.csv": ("company_id", "title", "city", "track", "min_years", "date", "url"),
}
KINDS = {"business", "team", "campus", "directory"}
TRACKS = {
    "campus": "明确校招",
    "general": "普通招聘，校招资格待核",
    "intern": "实习，转正条件待核",
    "unknown": "招聘对象待核",
}


def _rows(folder, filename):
    """Keep physical start lines even for quoted multiline fields. Never echo cell data."""
    expected = HEADERS[filename]
    try:
        handle = (folder / filename).open("r", encoding="utf-8-sig", newline="", errors="surrogateescape")
    except OSError:
        raise ValueError(f"{filename}:1: 无法打开输入文件") from None

    with handle:
        reader = csv.reader(handle, strict=True)
        line = 1
        try:
            if tuple(next(reader, ())) != expected:
                raise ValueError(f"{filename}:1: 表头应为 {','.join(expected)}")
            while True:
                line = reader.line_num + 1
                cells = next(reader, None)
                if cells is None:
                    return
                if not cells:
                    continue
                if len(cells) != len(expected):
                    raise ValueError(f"{filename}:{line}: 列数与表头不一致")
                if any(re.search(r"[\x00-\x08\x0b\x0c\x0e-\x1f\x7f\udc80-\udcff]", v) for v in cells):
                    raise ValueError(f"{filename}:{line}: 请检查 UTF-8 编码和控制字符")
                yield line, dict(zip(expected, (v.strip() for v in cells)))
        except (csv.Error, OSError):
            raise ValueError(f"{filename}:{line}: 无法读取 CSV 记录") from None


def _name(value):
    # Keep legal suffixes, branch names and punctuation. Similarity is not identity.
    return "".join(unicodedata.normalize("NFC", value).lower().split()).translate(
        str.maketrans("（）", "()")
    )


def _domain(value, at):
    """Compare whole host names only. Shared parent domains are not company IDs."""
    if not value:
        return ""
    host = value.lower().removesuffix(".")
    try:
        ascii_host = host.encode("idna").decode("ascii")
        if not host.isascii() and ascii_host.encode("ascii").decode("idna") != host:
            raise ValueError
    except (UnicodeError, ValueError):
        raise ValueError(f"{at}: 域名编码无效") from None
    labels = ascii_host.split(".")
    if (len(labels) < 2 or len(ascii_host) > 253 or labels[-1].isdigit()
            or any(not re.fullmatch(r"[a-z0-9](?:[a-z0-9-]{0,61}[a-z0-9])?", x) for x in labels)):
        raise ValueError(f"{at}: 请填写完整域名，不含协议和路径")
    return ascii_host


def _url_key(value, at):
    """Strip known tracking keys for comparison only. Keep article IDs and SPA routes."""
    try:
        parts = urlsplit(value)
        if (parts.scheme not in {"http", "https"} or not parts.hostname
                or parts.username is not None or parts.port == 0 or parts.netloc.endswith(":")
                or re.search(r'[\s\\<>"\x00-\x1f\x7f]|%(?![0-9a-fA-F]{2})', value)):
            raise ValueError
        host = _domain(parts.hostname, at)
    except ValueError:
        raise ValueError(f"{at}: url 需要不含账号的完整 HTTP 或 HTTPS 网址") from None
    keep = []
    for pair in parts.query.split("&"):
        key = unquote_plus(pair.partition("=")[0]).lower()
        if not key.startswith("utm_") and key not in {"gclid", "fbclid", "msclkid", "gh_src"}:
            keep.append(pair)
    return parts.scheme, host, parts.port, parts.path or "/", "&".join(keep), parts.fragment


def _check_record(row, at, required):
    for key in required:
        if not row[key]:
            raise ValueError(f"{at}: {key} 不能为空")
    try:
        if date.fromisoformat(row["date"]).isoformat() != row["date"]:
            raise ValueError
    except ValueError:
        raise ValueError(f"{at}: date 应为有效的 YYYY-MM-DD 日期") from None
    return _url_key(row["url"], at)


def _resolve(name_ids, domain_ids):
    """None means no key was supplied. An empty set means a supplied key did not match."""
    keys = [(label, ids) for label, ids in (("名称", name_ids), ("域名", domain_ids)) if ids is not None]
    for label, ids in keys:
        if len(ids) > 1:
            return None, f"{label}对应多家公司"
        if not ids:
            return None, f"{label}未命中名录"
    if len(keys) == 2 and name_ids != domain_ids:
        return None, "名称与域名指向不同公司"
    return next(iter(keys[0][1])), "和".join(label for label, _ in keys) + "唯一匹配"


CITY_ALIASES = {
    "shanghai": "上海", "beijing": "北京", "shenzhen": "深圳", "guangzhou": "广州",
    "hangzhou": "杭州", "nanjing": "南京", "suzhou": "苏州", "chengdu": "成都",
    "wuhan": "武汉", "hong kong": "香港", "hongkong": "香港",
    "tianjin": "天津", "chongqing": "重庆", "xian": "西安", "xi'an": "西安",
    "ningbo": "宁波", "wuxi": "无锡", "hefei": "合肥", "changsha": "长沙",
    "xiamen": "厦门", "qingdao": "青岛", "dalian": "大连", "fuzhou": "福州",
}
KNOWN_CITIES = frozenset(CITY_ALIASES.values())
UNCLEAR = {"", "-", "未知", "待核", "未注明", "待定", "不限", "全国", "中国", "远程", "多地",
           "unknown", "china", "anywhere", "remote", "hybrid", "tbd", "n/a"}


def _city_key(value):
    value = unicodedata.normalize("NFKC", value).strip().casefold().removesuffix("市")
    return CITY_ALIASES.get(value, value)


def _place(value):
    """Recognize city fields with a district or working arrangement, not substrings."""
    value = re.sub(r"(?:\s+|\s*[-–—·]\s*)(?:hybrid|on[ -]?site|混合办公|现场办公)$",
                   "", value.strip())
    district = re.fullmatch(r"(?:中国)?([一-龥]{2,3}?)市?\s*[-–—·]?\s*([一-龥]{1,5}区)", value)
    if district and district[1] in KNOWN_CITIES:
        return district[1]
    return _city_key(value)


def _location(value, target):
    value = unicodedata.normalize("NFKC", value).casefold().strip()
    city = _city_key(target)
    spellings = {city, *(alias for alias, key in CITY_ALIASES.items() if key == city)}
    names = "(?:" + "|".join(re.escape(name) for name in spellings) + ")"
    if re.search(r"(?:非|不含|不包括|不在|除|\bnot(?: in)?|\bexcept|\bexcluding)\s*[-:(]?\s*"
                 + names + r"市?(?:区|外|$|[\s,;/、()])|" + names + r"市?\s*[(]?(?:除外|不含|excluded)", value):
        return "fail", "明确排除目标城市"
    if re.search(r"远程|不限|待定|待核|\b(?:remote|anywhere|tbd|unknown)\b", value):
        return "review", "工作城市待核"
    tokens = {_place(v) for v in re.split(r"[,;、/|()]+", value)}
    if city in tokens:
        return "pass", "含目标城市"
    # Unrecognized free text can contain addresses or regions. Only a list
    # of known alternative cities is enough to rule out the target.
    places = tokens - {"", "中国", "china", "cn", "hybrid", "on-site", "onsite"}
    if places and places <= KNOWN_CITIES:
        return "fail", "不含目标城市"
    return "review", "工作城市待核"


def _evaluate(row, city, max_years):
    location, why = _location(row["city"], city)
    track = row["track"]
    years = row["min_years"]
    if not years:
        experience, note = "review", "经验要求待核"
    elif int(years) > max_years:
        experience, note = "fail", f"至少 {years} 年，超出上限"
    else:
        experience, note = "pass", f"最低经验 {years} 年"
    if "fail" in {location, experience}:
        status = "fail"
    elif location == experience == "pass" and track == "campus":
        status = "pass"
    else:
        status = "review"
    return {"status": status, "reasons": [why, TRACKS[track], note]}


def build(folder: Path, city: str = "上海", max_years: int = 2) -> dict:
    """Validate a three-file snapshot. No network, inferred aliases or wall-clock defaults."""
    folder = Path(folder)
    if not isinstance(city, str) or _city_key(city) in UNCLEAR:
        raise ValueError("请指定目标城市")
    if type(max_years) is not int or max_years < 0:
        raise ValueError("经验年限上限应为非负整数")
    companies = {}
    names, domains = defaultdict(set), defaultdict(set)
    for line, company in _rows(folder, "companies.csv"):
        at = f"companies.csv:{line}"
        cid = company["id"]
        if not cid or cid in companies or not company["name"]:
            raise ValueError(f"{at}: 需要唯一 id 和非空 name")
        names[_name(company["name"])].add(cid)
        if host := _domain(company["domain"], at):
            domains[host].add(cid)
        companies[cid] = dict(company, evidence=[], jobs=[], campus=False)

    unmatched = []
    stats = {"evidence_rows": 0, "job_rows": 0, "duplicates": 0}
    for line, item in _rows(folder, "evidence.csv"):
        at = f"evidence.csv:{line}"
        _check_record(item, at, ("source", "detail"))
        if item["kind"] not in KINDS:
            raise ValueError(f"{at}: kind 应为 business、team、campus 或 directory")
        name, host = _name(item["name"]), _domain(item["domain"], at)
        if not name and not host:
            raise ValueError(f"{at}: name 和 domain 至少填写一个")
        cid, reason = _resolve(names.get(name, set()) if name else None,
                               domains.get(host, set()) if host else None)
        stats["evidence_rows"] += 1
        if cid is None:
            unmatched.append(dict(item, line=line, reason=reason))
        else:
            company = companies[cid]
            company["evidence"].append(dict(item, line=line, match=reason))
            if item["kind"] == "campus":
                company["campus"] = True

    jobs = {}
    for line, job in _rows(folder, "jobs.csv"):
        at = f"jobs.csv:{line}"
        key = (job["company_id"], _check_record(job, at, ("title",)))
        if job["company_id"] not in companies:
            raise ValueError(f"{at}: company_id 不在企业名录")
        if job["track"] not in TRACKS:
            raise ValueError(f"{at}: track 应为 campus、intern、general 或 unknown")
        if job["min_years"] and not re.fullmatch(r"[0-9]{1,3}", job["min_years"]):
            raise ValueError(f"{at}: min_years 应为 0 至 999 的整数或留空")
        stats["job_rows"] += 1
        if key in jobs:
            previous = jobs[key]
            if any(job[k] != previous[k] for k in ("title", "city", "track", "min_years")):
                raise ValueError(f"{at}: 同一公司同一岗位网址与第 {previous['line']} 行信息冲突")
            stats["duplicates"] += 1
            if previous["date"] >= job["date"]:
                continue
        jobs[key] = dict(job, line=line)

    for job in jobs.values():
        company = companies[job["company_id"]]
        if job["track"] == "campus":
            company["campus"] = True
        company["jobs"].append({**job, **_evaluate(job, city, max_years)})
    return {"city": city.strip(), "max_years": max_years, "companies": list(companies.values()),
            "unmatched": unmatched, "stats": stats}
