"""An offline company-first review package. No requests or application actions."""
import argparse
import hashlib
import json
from pathlib import Path
import sqlite3
from .engine import build, HEADERS


def export(data, folder, output):
    """Save input fingerprints, traceable observations, and review queues together."""
    output.mkdir(parents=True, exist_ok=False)
    db = sqlite3.connect(output / 'atlas.sqlite3')
    try:
        db.executescript("""
        PRAGMA foreign_keys = ON;
        CREATE TABLE companies(id TEXT PRIMARY KEY, name TEXT, domain TEXT, industry TEXT,
            city TEXT, summary TEXT, campus INTEGER);
        CREATE TABLE evidence(line INTEGER PRIMARY KEY, company_id TEXT REFERENCES companies(id),
            kind TEXT, source TEXT, date TEXT, url TEXT, detail TEXT, name TEXT, domain TEXT, decision TEXT);
        CREATE TABLE jobs(line INTEGER PRIMARY KEY, company_id TEXT REFERENCES companies(id),
            title TEXT, city TEXT, track TEXT, min_years INTEGER, date TEXT, url TEXT, status TEXT, reasons TEXT);
        CREATE INDEX by_company ON evidence(company_id);
        CREATE INDEX by_status ON jobs(status, company_id);
        CREATE VIEW review AS
            SELECT c.id,c.name, j.title,j.status,j.reasons,j.url
            FROM companies c LEFT JOIN jobs j ON j.company_id=c.id;
        """)
        def evidence(item, cid=None):
            db.execute("INSERT INTO evidence VALUES(?,?,?,?,?,?,?,?,?,?)",
                       (item['line'],cid,item['kind'],item['source'],item['date'],item['url'],
                        item['detail'],item['name'],item['domain'],item.get('match') or item.get('reason')))
        with db:
            for company in data['companies']:
                db.execute("INSERT INTO companies VALUES(?,?,?,?,?,?,?)",
                           tuple(company[k] for k in HEADERS['companies.csv'])+(company['campus'],))
                for e in company['evidence']:
                    evidence(e, company['id'])
                for j in company['jobs']:
                    db.execute("INSERT INTO jobs VALUES(?,?,?,?,?,?,?,?,?,?)",
                               (j['line'],company['id'],j['title'],j['city'],j['track'],
                                int(j['min_years']) if j['min_years'] else None,j['date'],j['url'],
                                j['status'],' / '.join(j['reasons'])))
            for e in data['unmatched']:
                evidence(e)
    finally:
        db.close()
    (output/'review.json').write_text(json.dumps(data,ensure_ascii=False,indent=2)+'\n',encoding='utf-8')


def snapshot(folder, city='上海', max_years=2):
    def fingerprints():
        return {name:hashlib.sha256((folder/name).read_bytes()).hexdigest() for name in HEADERS}
    start=fingerprints()
    data=build(folder,city,max_years)
    if start != fingerprints():
        raise ValueError("输入在处理期间发生变化，请冻结数据后重试")
    return {**data,'sha256':start}


def main():
    parser=argparse.ArgumentParser(description=__doc__)
    parser.add_argument('--input',type=Path,default=Path('examples'))
    parser.add_argument('--out',type=Path,default=Path('private/review'))
    parser.add_argument('--city',default='上海')
    parser.add_argument('--max-years',type=int,default=2)
    args=parser.parse_args()
    try:
        data=snapshot(args.input,args.city,args.max_years)
        export(data,args.input,args.out)
    except FileExistsError:
        parser.error('输出目录已存在。请指定新的 --out，历史结果不会被覆盖。')
    except ValueError as exc:
        parser.error(str(exc))
    except (OSError,sqlite3.Error):
        parser.error('读写失败，请检查输入文件、目录权限和空间。')
    print(json.dumps(dict(companies=len(data['companies']),unmatched=len(data['unmatched']),
                          **data['stats']),ensure_ascii=False))
    print('已输出 review.json 和 atlas.sqlite3。可在离线页面的「岗位复核」打开 JSON。')


if __name__=='__main__':
    main()
