"""Validate and render the public observations; never read a private input."""
import argparse
import json
from collections import Counter
from datetime import date
from pathlib import Path
from urllib.parse import urlsplit

ROOT = Path(__file__).resolve().parents[1]
TYPES = {
    "district_candidate": "登记区候选",
    "former_legal_name": "历史名称",
    "historical_roster_area": "历史名单区字段",
    "group_transaction": "集团交易",
    "regional_hq_roster": "地区总部名录",
    "regional_hq_announcement": "地区总部公告",
    "division_hq_announcement": "事业部总部公告",
    "innovation_platform": "开放创新平台公告",
    "rd_center_award": "外资研发中心公告",
    "employment_survey_2024": "2024 浦东就业监测名单",
    "software_revenue_2023": "2023 软信业营收百强",
    "software_growth_2023": "2023 软信业高成长百家",
}
PUBLIC_DOMAINS = {
    "www.pudong.gov.cn", "www.xuhui.gov.cn", "www.shanghai.gov.cn", "www.shhk.gov.cn",
    "www.sheitc.sh.gov.cn", "stcsm.sh.gov.cn", "news.siemens.com", "www.wind.com.cn",
}
DISTRICTS = set("黄浦区 徐汇区 长宁区 静安区 普陀区 虹口区 杨浦区 闵行区 宝山区 嘉定区 浦东新区 金山区 松江区 青浦区 奉贤区 崇明区".split())

def check_source(url):
    p = urlsplit(url)
    if (p.scheme != "https" or p.netloc not in PUBLIC_DOMAINS or
            (p.query and not (p.netloc == "www.pudong.gov.cn" and p.path ==
                             "/pudong-interaction-front/xyfn/list" and p.query == "menuTag=6&type=6")) or
            (p.fragment and p.fragment != "page=2") or
            not p.path or any(c in url for c in '<>[]()|\t\r\n ')):
        raise ValueError("Unapproved or malformed public source URL")


def validate(data, directory):
    if set(data) != {"as_of", "directory_date", "rows"}:
        raise ValueError("Unexpected top-level fields")
    day = date.fromisoformat(data["as_of"])
    if data["directory_date"] != directory["date"]:
        raise ValueError("Wrong company snapshot")
    names = {row["id"]: row["name"] for row in directory["rows"]}
    refs = set()
    for row in data["rows"]:
        if set(row) != {"lei", "kind", "value", "source", "observed_on"}:
            raise ValueError("Unexpected observation fields")
        lei, kind, value = row["lei"], row["kind"], row["value"]
        key = lei, kind, row["source"]
        if lei not in names or kind not in TYPES or key in refs:
            raise ValueError("Invalid LEI, category, or duplicate observation")
        refs.add(key)
        if (not isinstance(value, str) or not 0 < len(value) <= 100 or
                not value.isprintable() or any(c in value for c in "<>[]|@") or
                date.fromisoformat(row["observed_on"]) > day):
            raise ValueError("Invalid public claim or date")
        if kind == "district_candidate" and value not in DISTRICTS:
            raise ValueError("District candidates must not contain full addresses")
        check_source(row["source"])
    return names


def render(data, directory):
    names = validate(data, directory)
    rows = data["rows"]
    sizes = Counter(x["kind"] for x in rows)
    lines = [
        "# 公司补证 · Company observations", "",
        f"观察批次：{data['as_of']}。独立核对 {len(set(x['lei'] for x in rows))} 个已收录主体，"
        f"记录 {len(rows)} 条带出处的观察。不是新增法人。", "",
        "[下载补证 JSON](../data/observations.json) · [GLEIF 公司名录](../data/shanghai.json)", "",
        "本页只链接外部原件，不分发原始名单、排名、单位代码、地址或联系方式。原件权利归各方；"
        "GLEIF 的 CC0 声明只适用于 GLEIF 参考数据，不延伸到外部原件。", "",
        "监测名单和行业名单只记录特定年份的入表事实，不证明当前经营或招聘。总部、事业部、"
        "研发和创新平台各自记录，不作为工商登记区或招聘证据。登记区候选不覆盖基表，"
        "也不代表办公地点。品牌集团交易不推定上海法人股比。", "",
        "就业监测名单以唯一法定名称和单位代码双重匹配；软信业名单使用唯一法定名称。"
        "其余项逐条核对公告。链接查到历史原件时，以原件标明的日期为准。", "",
        "| 类型 | 条数 |", "| --- | ---: |",
    ]
    lines += [f"| {TYPES[k]} | {sizes[k]} |" for k in TYPES if sizes[k]]
    lines += [""]
    for kind in TYPES:
        group = sorted((r for r in rows if r["kind"] == kind),
                       key=lambda r: (names[r["lei"]], r["lei"], r["source"]))
        if not group:
            continue
        lines += [f"## {TYPES[kind]}", "", "| 法定主体（链接到 LEI） | 观察 | 原件 |", "| --- | --- | --- |"]
        for r in group:
            lei = r["lei"]
            name = names[lei].replace("|", "｜").replace("[", "［").replace("]", "］")
            lines.append(f"| [{name}](https://api.gleif.org/api/v1/lei-records/{lei}) | "
                         f"{r['value']} | [查看]({r['source']}) |")
        lines += [""]
    return "\n".join(lines)


def main():
    cli = argparse.ArgumentParser()
    cli.add_argument("--check", action="store_true")
    args = cli.parse_args()
    data = json.loads((ROOT / "data/observations.json").read_text(encoding="utf-8"))
    directory = json.loads((ROOT / "data/shanghai.json").read_text(encoding="utf-8"))
    out = ROOT / "docs/observations.md"
    rendered = render(data, directory)
    if args.check:
        if out.read_text(encoding="utf-8") != rendered:
            raise SystemExit("Company observations page must be regenerated")
    else:
        out.write_text(rendered, encoding="utf-8")


if __name__ == "__main__":
    main()
