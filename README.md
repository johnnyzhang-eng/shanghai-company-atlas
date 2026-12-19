# 上海公司图谱 · Shanghai Company Atlas

**先选值得研究的公司，再核对具体岗位。** 一个能离线运行的上海公司研究工具。可以从名称线索和登记地区建立短名单，查明每项信息的出处，给条件不全的岗位留下复核位置。

[打开交互图谱](https://johnnyzhang-eng.github.io/shanghai-company-atlas/) · [公司名录](https://johnnyzhang-eng.github.io/shanghai-company-atlas/#directory) · [统计口径](docs/method.md) · [公司补证](docs/observations.md) · [效果验证方案](docs/evaluation.md)

[![上海公司图谱的公开名录来源、按名关联、重复行和标签分布](docs/atlas.png)](https://johnnyzhang-eng.github.io/shanghai-company-atlas/)

## 试着回答三个问题

1. **近 30 万行为什么没对上？** 点橙色分支，查看 16 批稳岗返还公示。点年份缩小范围，再点批次核对公告。无法关联的行没有主表标签。
2. **怎么找到招聘推荐之外的公司？** 进入公司名录，选择「贸易与物流」，再试「航运」或「供应链」。按名称找线索，回到原件确认主体。导出所选公司，继续查产品、团队和官方招聘渠道。登记区和实际工位可能不同。
3. **哪些岗位值得先核？** 打开岗位复核，看看同名不同地点、职位链接带追踪参数、招聘对象不明时系统怎么处理。这里用的是虚构示例，方便检查每一条规则。

## 数据可以追到哪一步？

| 入口 | 可核对的范围 | 不宜据此推断 |
| --- | --- | --- |
| 来源图谱 | 2026-12-16 的历史汇总。789,987 行来源里，492,944 行按名关联到 185,534 条记录。主表共 215,568 条 | 独立在营企业数、上海覆盖率 |
| 公司名录 | 根据 [GLEIF 开放数据](https://www.gleif.org/en/about/open-data/) 另行构建。2026-12-18 快照含 3,554 条，提供 LEI 原件入口 | 整个主表、实际办公地点、公司优劣或当前在招 |
| 岗位复核 | 5 家虚构公司、7 行来源、6 行岗位。按公司和链接去重后保留 5 个岗位 | 实时职位、真实投递或面试结果 |

上述三个入口的样本独立。历史图谱只分发聚合计数，不包含历史公司清单。可复算汇总、重放小型测试数据，无法只靠此仓库逐行复审历史原件。

### 公司补证

[公司补证](docs/observations.md)是对公开 LEI 样本的独立证据层，不改变名录基表。首批
包括政府名录交叉匹配、总部／研发等公告、历史名称和登记区候选。每条只记可复核的
事实摘要、LEI、观察日和原件链接；不复制原始榜单，不把历史入表当作当前经营或在招。
可下载[机器可读 JSON](data/observations.json)。

## 在本地运行

直接下载并打开 [docs/index.html](https://github.com/johnnyzhang-eng/shanghai-company-atlas/raw/main/docs/index.html) 即可离线使用。整页含数据和脚本，打开外部原件才需要联网。页面没有分析脚本或上传接口。请用自己信任的本地副本打开个人文件。

命令行只用 Python 3.11 及以上版本的标准库。在项目根目录执行。

```sh
python3 -m jobhunter --input examples --out private/first
python3 -m jobhunter.evaluate demo
python3 -m unittest discover -s tests
python3 scripts/build_site.py
```

将 `private/first/review.json` 拖到本地文件选择器或从「岗位复核」打开。也可在 `private/first/atlas.sqlite3` 运行以下查询。没有岗位的公司也保留在结果里。

```sql
SELECT name, title, status, reasons FROM review ORDER BY name, title;
SELECT line, decision FROM evidence WHERE company_id IS NULL;
```

### 换成自己的数据

复制 [examples](examples) 的三个表头到新建的 `private/input/`。用导出的 `companies.csv` 替换公司表，自行填写来源和岗位。没有记录的表只留表头。不要把示例公司的证据关联到真实公司。

```sh
python3 -m jobhunter --input private/input --out private/run-01 --city 上海 --max-years 2
```

- [公司表](examples/companies.csv) 用唯一的 `id` 对应你要研究的主体。官网域名不含路径，拿不准就留空。
- [来源表](examples/evidence.csv) 保留原名、域名、类型、出处、观察日、网址和摘要。类型为 `business / team / campus / directory`。名称与域名若同时提供，必须各自唯一命中同一主体。冲突保留在待核清单。
- [岗位表](examples/jobs.csv) 的 `company_id` 对应公司表，`track` 用 `campus / intern / general / unknown`。最低经验年限不明时留空。观察日按 YYYY-MM-DD 填写。每次请用新的输出目录。

### 可选的公开数据入口

指定一个公开招聘看板，或传入原始 JSON 文件。示例使用 Lever 的演示看板。先核对看板归属，再使用公司表中的真实编号。导入器不会根据职位标题猜测校招资格，也不会提交申请。

```sh
python3 -m jobhunter.boards --provider lever --board leverdemo --company-id demo --output private/board.csv
python3 scripts/fetch_gleif.py --output private/new-directory.json
```

支持 [Greenhouse](https://docs.greenhouse.io/job-board.html#list-jobs)、[Lever 全球站](https://github.com/lever/postings-api#get-a-list-of-job-postings) 与 [Ashby](https://developers.ashbyhq.com/docs/public-job-posting-api)。用 `--input private/board.json` 替换 `--board` 可离线处理。接口变更、缺页、超时均可能影响结果。大看板有 24 MiB 和 120 秒读取预算，Lever 还限制 50 页。请求失败时不将结果写成零岗位。请遵守来源的使用条件，勿直接发布第三方职位原文。

## 怎样检验投递质量？

同一批岗位的前十名，与相同人时内找到的机会数，是两项独立实验。比较时给招聘网站一侧同等的公司筛选和官网复查能力。仓库提供[计分器和合成样例](docs/evaluation.md)，尚无证明面试邀请率提高的对照结果。

## English

Shanghai Company Atlas explores employers before vacancies. Trace historical source counts in the interactive Sankey, browse a separate CC0 company sample, and review fictional or local job leads. The standalone HTML works offline. Python builds traceable SQLite and JSON snapshots and scores two controlled comparisons. No registration, model key or external package is required.

GLEIF reference data is available under [CC0 1.0](https://www.gleif.org/en/meta/lei-data-terms-of-use). The sample is independently filtered. GLEIF does not endorse this project. This data notice applies to the GLEIF records only.
