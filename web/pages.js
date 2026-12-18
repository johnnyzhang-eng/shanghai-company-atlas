const repo='https://github.com/johnnyzhang-eng/shanghai-company-atlas';
const link=(url,s)=>'<a href="'+esc(url)+'" target="_blank" rel="noopener noreferrer">'+esc(s)+' ↗</a>';
function heading(index,title,desc){
  return '<div class="intro"><div><div class="over">SHANGHAI COMPANY ATLAS <span>/</span> '+index+'</div><h1>'+title+'</h1><p>'+desc+'</p></div></div>';
}
const picked=new Set();
const topics={'贸易与物流':'贸易|物流|货运|运输|航运|仓储|供应链','汽车与装备':'汽车|装备|机械|机电|电气|工业','医疗健康':'医疗|医药|生物|制药|健康','信息与电子':'数据|信息|电子|软件|通信|网络|半导体|计算机','消费与食品':'零售|消费|食品|饮料|服饰|餐饮','能源与化工':'化工|能源|石油|新能源|电力','咨询与服务':'咨询|服务|顾问|管理'};
let page=0,district=null,onlyPicked=false,topic='';
const districts=new Map();
for(const row of D.rows) districts.set(row.district,(districts.get(row.district)||0)+1);
const sorted=[...districts].sort((a,b)=>b[1]-a[1]);
$('directory').innerHTML=heading('02','从公司开始','搜索 '+num(D.rows.length)+' 条上海注册公司样本，选出想了解的企业。这里仅展示 GLEIF 登记字段，不判断企业是否正在招聘。')+
  '<div class="bunch"><aside class="side panel" id="districts"></aside><article class="panel">'+
  '<div class="subtop"><h2>开放样本 <span class="date">GLEIF · '+esc(D.date)+'</span></h2><a href="#method" class="mini">怎么看这批数据？</a></div>'+
  '<div class="toolbar"><input type="search" id="q" placeholder="搜中文名、英文名或 LEI" aria-label="搜索公司">'+
  '<select id="registration" aria-label="LEI 状态"><option value="">全部 LEI 状态</option><option value="ISSUED">已签发</option><option value="LAPSED">续期逾期</option></select>'+
  '<button id="english" aria-pressed="false">有英文名</button><button id="clearDirectory">清空条件</button></div>'+
  '<div id="topics" class="tags"></div><div class="mini">仅按名称关键词找线索，可能跨类重叠。实际业务和所属行业请查企业原件。</div>'+
  '<div class="subtop"><div id="found" aria-live="polite"></div><div class="toolbar"><button id="shortlist" class="plain"></button><button id="save" class="plain">导出所选 CSV ↓</button></div></div>'+
  '<p class="note">所选仅保留在本页，刷新即清空。导出的 companies.csv 可用于本地岗位复核。LEI 续期状态仅针对编码。</p>'+
  '<div id="records"></div><div id="pager" class="subtop"></div></article></div>';
function directory(){
  const search=$('q').value.toLowerCase().trim().split(/\s+/);
  const status=$('registration').value;
  const english=$('english').getAttribute('aria-pressed')==='true';
  $('english').classList.toggle('selected',english);
  $('districts').innerHTML='<div class="subtop"><b>注册地址</b><span>全样本</span></div>'+[[null,D.rows.length],...sorted].map(([key,n],i)=>
  '<button class="'+(key===district?'selected':'')+'" data-district="'+i+'">'+(key===null?'全部':esc(key)||'区名待核')+'<span>'+num(n)+'</span></button>').join('');
  $('topics').innerHTML=['',...Object.keys(topics)].map(k=>'<button class="pill '+(topic===k?'selected':'')+'" aria-pressed="'+(topic===k)+'" title="'+(topics[k]||'不限公司名关键词')+'" data-topic="'+k+'">'+(k||'全部方向')+'</button>').join('');
  const match=new RegExp(topics[topic]||'');
  const filtered=D.rows.filter(r=>match.test(r.name)&&(district===null||r.district===district)&&(!onlyPicked||picked.has(r.id))&&(!status||r.status===status)&&(!english||r.en)&&search.every(s=>[r.id,r.name,r.en].join(' ').toLowerCase().includes(s)));
  const pages=Math.max(1,Math.ceil(filtered.length/12));
  page=Math.max(0,Math.min(page,pages-1));
  $('found').innerHTML='<b>'+num(filtered.length)+'</b> 条记录';
  $('shortlist').textContent=(onlyPicked?'查看全部':'只看所选')+' · '+picked.size;
  $('shortlist').classList.toggle('selected',onlyPicked);
  $('save').disabled=!picked.size;
  $('records').innerHTML=filtered.slice(page*12,page*12+12).map(r=>
  '<div class="record"><section><h3>'+esc(r.name)+'</h3><p>'+esc(r.en)+'</p><p>注册区　'+esc(r.district||'待核')+'　·　总部城市　'+esc(r.hq||'待核')+'</p><div class="mini">'+esc(r.id)+' · '+esc(r.status)+'</div></section>'+
  '<button class="plain '+(picked.has(r.id)?'selected':'')+'" data-add="'+esc(r.id)+'" aria-pressed="'+picked.has(r.id)+'">'+(picked.has(r.id)?'✓ 已选':'+ 选入')+'</button>'+
  link('https://search.gleif.org/#/record/'+encodeURIComponent(r.id),'核对原件')+'</div>').join('')||'<div class="proof">没有符合当前条件的记录。试试清空条件，或改用名称中的两个关键词。</div>';
  $('pager').innerHTML='<button class="plain" data-move="-1" '+(!page?'disabled':'')+'>← 上一页</button><span class="mini">'+(page+1)+' / '+pages+'</span><button class="plain" data-move="1" '+(page>=pages-1?'disabled':'')+'>下一页 →</button>';
}
$('q').oninput=$('registration').onchange=()=>{page=0;directory();};
$('directory').onclick=e=>{
  const b=e.target.closest('button');if(!b)return;
  const d=b.dataset;
  if(d.add){picked.has(d.add)?picked.delete(d.add):picked.add(d.add);}
  else if(d.move){page+=+d.move;$('directory').scrollIntoView();}
  else if(b.id==='save'){
    const rows=[['id','name','domain','industry','city','summary'],...D.rows.filter(r=>picked.has(r.id)).map(r=>[r.id,r.name,'','','上海','GLEIF 法定地址在上海，实际工作地待核'])];
    const csv=rows.map(row=>row.map(v=>'"'+(/^[=+@\-\t\r]/.test(v)?"'":"")+v.replaceAll('"','""')+'"').join(',')).join('\r\n');
    const a=document.createElement('a');a.href=URL.createObjectURL(new Blob(['\uFEFF',csv],{type:'text/csv;charset=utf-8'}));a.download='companies.csv';a.click();setTimeout(()=>URL.revokeObjectURL(a.href),1500);
  }else{
    page=0;
    if(d.topic!==undefined)topic=topic===d.topic?'':d.topic;
    if(d.district!==undefined)district=+d.district?sorted[+d.district-1][0]:null;
    if(b.id==='english')b.setAttribute('aria-pressed',b.getAttribute('aria-pressed')!=='true');
    if(b.id==='shortlist')onlyPicked=!onlyPicked;
    if(b.id==='clearDirectory'){
      $('q').value='';$('registration').value='';$('english').setAttribute('aria-pressed','false');
      district=null;onlyPicked=false;topic='';
    }
  }
  directory();
};
let review=example,queue='all';
const labels={pass:'初筛通过',review:'待核',fail:'条件不符',none:'未收录岗位'};
$('jobs').innerHTML=heading('03','先核条件，再排顺序','打开一份本地复核结果，或先看虚构案例。公司是否值得研究，和眼前这个岗位能否申请，是两个问题。')+
  '<article class="panel"><div class="subtop"><h2 id="reviewName"></h2><div class="toolbar"><label class="file">打开本地 review.json<input id="open" type="file" accept=".json,application/json"></label><button id="restore" class="plain">载入示例</button></div></div><div id="message" role="alert"></div><div id="jobTotals"></div><div class="toolbar" id="queue"></div><details><summary>怎么导入自己的名单？</summary><p class="note">在公司名录导出 companies.csv，按仓库 examples 里的模板准备 evidence.csv 和 jobs.csv。将三份 CSV 放进 private/input/，在项目根目录运行 <code>python3 -m jobhunter --input private/input</code>，打开 private/review/review.json。数据只在本页读取，不会上传。请只打开自己生成的文件。</p></details></article><div id="cases"></div>';
function jobs(){
  const data=review;
  const counts={pass:0,review:0,fail:0,none:0};
  const rank=c=>c.jobs.some(j=>j.status==='pass')?0:c.jobs.some(j=>j.status==='review')?1:!c.jobs.length?2:3;
  for(const c of data.companies){if(!c.jobs.length)counts.none++;for(const j of c.jobs)counts[j.status]++;}
  $('reviewName').textContent=(data===example?'虚构案例':'本地结果')+' · '+data.city+' · 经验上限 '+data.max_years+' 年';
  $('jobTotals').innerHTML='<p>'+data.companies.length+' 家公司　·　'+esc(data.stats.job_rows)+' 行岗位，合并 '+esc(data.stats.duplicates)+' 条重复　·　'+data.unmatched.length+' 条来源未能归属</p><div class="proof">先看满足城市、校招和经验要求的岗位，再看待核项。初筛未核实截止日期、具体职责和申请入口。企业有校招记录也不能自动放行普通招聘。</div>';
  $('queue').innerHTML=Object.entries({all:'全部公司',...labels}).map(([k,v])=>'<button class="pill '+(queue===k?'selected':'')+'" data-queue="'+k+'">'+v+(k==='all'?'':' · '+counts[k]+(k==='none'?' 家':' 岗'))+'</button>').join('');
  const shown=data.companies.filter(c=>queue==='all'||(queue==='none'?!c.jobs.length:c.jobs.some(j=>j.status===queue))).sort((a,b)=>rank(a)-rank(b));
  $('cases').innerHTML=(shown.map(c=>'<article class="panel group"><div class="subtop"><h2>'+esc(c.name)+'</h2><span>'+esc(c.industry)+'　'+esc(c.city)+'</span></div><p class="note">'+esc(c.summary)+'</p>'+
    c.jobs.filter(j=>queue==='all'||j.status===queue).map(j=>'<div class="result"><div><b>'+esc(j.title)+'</b>　'+esc(j.city||'地点未注明')+'<p>'+j.reasons.map(esc).join(' · ')+'</p><p>jobs.csv 第 '+esc(j.line)+' 行 · '+esc(j.date)+' · '+esc(j.url)+'</p></div><span class="status '+j.status+'">'+labels[j.status]+'</span></div>').join('')+
    (!c.jobs.length?'<p class="proof">暂未收录岗位。保留企业线索，后续核对招聘渠道。</p>':'')+
    (c.evidence.length?'<details><summary>来源与匹配依据 · '+c.evidence.length+' 条</summary>'+c.evidence.map(r=>'<div class="proof">'+esc(r.source)+' · '+esc(r.date)+' · '+esc(r.match)+'<br>'+esc(r.detail)+'<br>'+esc(r.url)+' · evidence.csv 第 '+esc(r.line)+' 行</div>').join('')+'</details>':'')+'</article>').join('')||'<p class="proof">该组没有记录。</p>')+
    (data.unmatched.length?'<article class="panel"><h3>暂不合并的线索</h3>'+data.unmatched.map(r=>'<div class="proof">evidence.csv 第 '+esc(r.line)+' 行 · '+esc(r.reason)+'<br>'+esc(r.name)+'　'+esc(r.domain)+'</div>').join('')+'</article>':'');
}
$('queue').onclick=e=>{if(e.target.dataset.queue){queue=e.target.dataset.queue;jobs();}};
$('restore').onclick=()=>{review=example;queue='all';$('message').textContent='';jobs();};
$('open').onchange=async e=>{
  const file=e.target.files[0];if(!file)return;
  e.target.value='';
  try{
    if(file.size>12000000)throw Error();
    const x=JSON.parse(await file.text());
    if(typeof x?.city!=='string'||!Number.isInteger(x.max_years)||!x.stats||!Array.isArray(x.unmatched)||!Array.isArray(x.companies)||x.unmatched.some(r=>!r)||
       !x.companies.every(c=>typeof c.name==='string'&&Array.isArray(c.jobs)&&Array.isArray(c.evidence)&&c.evidence.every(Boolean)&&c.jobs.every(j=>['pass','review','fail'].includes(j.status)&&Array.isArray(j.reasons))))throw Error();
    review=x;queue='all';jobs();$('message').textContent='';
  }catch{$('message').textContent='读取失败。请选择本项目生成的 review.json（最大 12 MB）。';}
};
$('method').innerHTML=heading('04','怎样知道它有没有用？','多找出一些公司，只说明发现范围变了。要判断优先级是否更好，还要对照相同岗位、相同时间和后续真实结果。')+
  '<article class="panel method"><div class="subtop"><h2>先筛公司，能补上什么？</h2><span class="status review">真实投递效果尚未验证</span></div><p>从招聘网站按职位找，可以快速对比正在发布的机会，也可以用企业筛选并回到官网核对。公司图谱先按名称中的行业线索和注册地址初选，再查实际业务、团队、招聘入口和岗位。暂时没有职位的企业也能留下来。代价是要维护名称、归属、日期和证据。</p><p><strong>例子</strong>　想找物流数据岗，可以先查航运、仓储和供应链软件公司，再看它们有没有调度或预测团队。即使集团在上海注册，岗位正文写了其他城市，仍以岗位为准。两个同名岗位的编号不同，也要分别核对开放状态。</p></article>'+
  '<div class="duo"><article class="panel method"><h2>同一批岗位，谁排得更准？</h2><p>冻结同一候选池。A 只看岗位字段，B 增加企业与团队证据，各取前 10 个。隐藏来源和排名，按职责、工作地、资格、收件入口及个人意愿盲审。共有岗位只判一次，待核、空位和明确不符分开。</p><div class="proof">合成示例　A 有用 1 个，B 有用 2 个。A 独有的另 1 个尚待核，净差可能为 0 到 1 个，暂不能断定 B 胜出。</div></article>'+
  '<article class="panel method"><h2>同样时间，谁找到更多？</h2><p>招聘网站与先筛公司两路交替进行，条件、人时和官网复核权限相同。搜索、去重和查证都计时。按招聘方与岗位编号合并，比较每人每小时确认有用的岗位数。另报查错地点、过期和不满足门槛的次数。</p><div class="proof">只有实际申请后才记录有效提交和面试邀请。同一岗位不重复投递，自动回执不计面试。候选人自行选择带来的偏差另列。</div></article></div>'+
  '<article class="panel method"><h2>三处容易让人误判的数据</h2><p><strong>招聘标签过宽</strong>　历史一批 40,279 条记录里，普通招聘也曾触发校招标签。要求有校招、管培或应届依据后，保留 3,100 条，撤下 5,191 条，新增 585 条。另有活动或日程记录 205 条，重叠 15 条。合并后是 3,875 条线索，不能据此声称准确率提高。</p><p><strong>外资线索混用</strong>　5,013 条宽口径线索涵盖历史投资、商会与代表机构等。另按境外并表母公司证据统计有 169 条。两个字段独立保留，集团关系仍需核实，无法直接推出本地团队的工作语言。</p><p><strong>同名与重复</strong>　多站转载可能来自同一原件。历史汇总只做规范名称关联。岗位复核另查名称、域名与职位链接，冲突不自动合并。现有回放和合成测试能检查规则，无法证明真实求职效果。</p><div class="rule"></div>'+link(repo+'/blob/main/docs/evaluation.md','查看对照试验与计分示例')+'</article>'+
  '<article class="panel method"><h2>这三份数据能回答什么？</h2><p><strong>来源图谱</strong>　2026 年 12 月 16 日的名录汇总。'+num(total)+' 行公开来源按规范化名称关联到主表。只发布聚合计数和公示入口，不分发名单。来源占比不代表全市覆盖率。</p><p><strong>公司名录</strong>　'+esc(D.date)+' 的 GLEIF 开放数据，'+num(D.sourceCount)+' 条候选中保留 '+num(D.rows.length)+' 条。'+esc(D.scope)+' 区名从法定地址正文中提取，缺失或冲突时留空。英文名和总部城市来自登记字段，缺失不代表没有。</p><p><strong>岗位复核</strong>　虚构的公司与岗位，供离线检验规则。打开你自己生成的文件只替换该页结果。三个页面的编号、时间和范围独立，不能直接拼接。</p><div class="rule"></div>'+link(D.source,'GLEIF 查询')+'　'+link(D.terms,'CC0 数据条款')+'　'+link(repo+'/blob/main/docs/method.md','统计口径与复算')+'</article>';
function route(){
  const id=['directory','jobs','method'].includes(location.hash.slice(1))?location.hash.slice(1):'flow';
  document.querySelectorAll('main>section').forEach(el=>el.hidden=el.id!==id);
  document.querySelectorAll('nav a').forEach(a=>{a.classList.toggle('active',a.hash==='#'+id);if(a.hash==='#'+id)a.setAttribute('aria-current','page');else a.removeAttribute('aria-current');});
  window.scrollTo(0,0);
}
showFlow();directory();jobs();route();
window.addEventListener('hashchange',route);
