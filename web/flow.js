'use strict';
const $ = id => document.getElementById(id);
const {flow:F, directory:D, example} = JSON.parse($('dataset').textContent);
const num = n=>n.toLocaleString('en-US');
const esc = v=>String(v??'').replace(/[&<>"']/g,c=>({'&':'&amp;','<':'&lt;','>':'&gt;','"':'&quot;',"'":'&#39;'}[c]));
const pct = (n,d)=> !d?'—':n>0&&n/d<0.0001?'<0.01%':(100*n/d).toFixed(2)+'%';
const sum = a=>a.reduce((n,x)=>n+x,0);
const count = list=>sum(list.map(c=>c.n));
const colors=['#5f77b8','#c28a41','#14877b','#ae586a','#7560ac','#5596af'];
const order=[2,0,1,5,4,3];
const sourceNames=['科技、产业与商务','登记监管与开放数据','市、区政务公示','年报与市场披露','全球法人编码 LEI','行业与招聘等'];
const short=['科技与商务','监管与开放数据','市、区政务','年报披露','全球法人编码','行业与招聘'];
const outside=count(F.outsideDetail);
const joined=F.groups.map((_,i)=>sum(F.cells.map(c=>c.n*c.r[i])));
const raw=joined.map((n,i)=>n+F.outside[i]),total=sum(raw),matches=sum(joined);
const all=count(F.cells),hit=count(F.cells.filter(c=>c.h)),extra=matches-hit,other=all-hit;
const stages={all:'全部来源',hit:'已匹配',miss:'本次未按名称对上主表',unique:'匹配后去重',extra:'重复来源行',other:'其余主表记录',master:'主表全部'};
const newState=()=>({stage:'all',source:-1,tags:[],host:-1,batch:-1,year:0});
let state=newState();
function bar(label,n,d,attr,on=false,color='#29867b'){
  const width=d?n*100/d:0;
  const tag=attr?'button':'div';
  return '<'+tag+' class="bar '+(on?'on':'')+'" '+attr+(attr?' aria-pressed="'+on+'"':'')+'><span>'+esc(label)+'</span><span class="rail"><i style="width:'+width+'%;background:'+color+'"></i></span><strong>'+num(n)+'</strong><small>'+pct(n,d)+'</small></'+tag+'>';
}
function head(title,n,sub){
  return '<div class="subtop"><h3>'+title+'</h3><span>'+n+'</span></div><p class="note">'+sub+'</p>';
}
function draw(){
  const {stage,source}=state;
  let svg='';
  const rect=(x,y,w,h,fill)=>'<rect x="'+x+'" y="'+y+'" width="'+w+'" height="'+h+'" rx="'+Math.min(2,h/2)+'" fill="'+fill+'"/>';
  const text=(x,y,s,cls='label',color='',end=false)=>'<text x="'+x+'" y="'+y+'" class="'+cls+'" style="fill:'+color+'" text-anchor="'+(end?'end':'start')+'">'+esc(s)+'</text>';
  function button(cmd,title,content,active=true){
    return '<g tabindex="0" role="button" aria-label="'+esc(title)+'" data-pick="'+cmd+'" opacity="'+(active?'1':'.24')+'"><title>'+esc(title)+'</title>'+content+'</g>';
  }
  function ribbon(x,y,x2,y2,n,col,opacity){
    const k=(x2-x)*.49,h=n*scale;
    const path='M'+x+' '+y+' C'+(x+k)+' '+y+' '+(x2-k)+' '+y2+' '+x2+' '+y2+'v'+h+' C'+(x2-k)+' '+(y2+h)+' '+(x+k)+' '+(y+h)+' '+x+' '+(y+h)+'Z';
    return '<path d="'+path+'" fill="'+col+'" opacity="'+opacity+'"/>';
  }
  const scale=0.000228;
  const mY=83,uniqueY=83,missY=215,extY=158,masterY=83,otherY=masterY+hit*scale+24;
  const srcX=222,mid=480,next=726,last=977;
  const normal=stage==='all'||stage==='master';
  const isHit=normal||['hit','unique','extra'].includes(stage);
  const noSource=source<0;
  const titles=[[0,'01　公开名录索引',total,'all'],[mid-8,'02　按名称关联',matches,'hit'],[next-8,'03　合并重复行',hit,'unique'],[last-6,'04　主表记录',all,'master']];
  for(const [x,t,n,cmd] of titles){
    svg+=button(cmd,t+' '+num(n),text(x,24,t,'caption')+text(x,56,num(n),'amount'));
  }
  let dy=mY,oy=missY,sy=78;
  for(const i of order){
    const h=scale*raw[i],yh=joined[i]*scale;
    if(F.outside[i]){
      svg+=button('miss',stages.miss,ribbon(srcX+9,sy+yh,mid,oy,F.outside[i],'#e69159',.5), (normal||stage==='miss')&&(noSource||source===i));
      oy+=F.outside[i]*scale;
    }
    svg+=button('j'+i,sourceNames[i]+' · '+num(raw[i])+' 行，其中 '+num(joined[i])+' 行匹配',ribbon(srcX+9,sy,mid,dy,joined[i],colors[i],.43),isHit&&(noSource||source===i));
    const labelY=[135,169,95,277,246,214][i];
    const y=sy+h/2;
    let line='<path d="M193 '+(labelY-4)+' L204 '+(labelY-4)+' L219 '+y+'" fill="none" stroke="'+colors[i]+'" opacity=".68"/>';
    line+=rect(0,labelY-17,193,23,'transparent')+rect(1,labelY-10,8,8,colors[i])+text(16,labelY,sourceNames[i])+text(193,labelY,num(raw[i]),'val',colors[i],true)+rect(srcX,sy,9,h,colors[i]);
    svg+=button('s'+i,sourceNames[i]+' '+num(raw[i])+' 行，占索引 '+pct(raw[i],total),line, (noSource||i===source)&&stage!=='other'&&(stage!=='miss'||F.outside[i]>0));
    dy+=yh;sy+=h+4;
  }
  svg+=button('hit','已匹配 '+num(matches)+' 行',rect(mid,mY,10,matches*scale,'#266f69'),isHit);
  svg+=button('miss',stages.miss,rect(mid,missY,10,outside*scale,'#ce6e3e')+text(mid+22,missY+25,stages.miss,'label','#994322')+text(mid+22,missY+48,num(outside)+' 行 · '+pct(outside,total),'val','#994322'),normal||stage==='miss');
  svg+=button('unique','按主表编号去重，每条记录计一次',ribbon(mid+10,mY,next,uniqueY,hit,'#238578',.47)+rect(next,uniqueY,10,hit*scale,'#167a6d')+ribbon(next+10,uniqueY,last,masterY,hit,'#288474',.72),isHit&&stage!=='extra');
  svg+=button('extra','关联到同一编号的额外来源行',ribbon(mid+10,mY+hit*scale,next,extY,extra,'#8095ab',.39)+rect(next,extY,10,extra*scale,'#768b9d')+text(next+21,extY+36,'同一记录的额外来源')+text(next+21,extY+57,num(extra)+' 行','val','#526477'),normal||stage==='extra'||stage==='hit');
  svg+=button('other','主表中未由本次索引关联的记录',rect(899,otherY,7,other*scale,'#8268a5')+ribbon(906,otherY,last,masterY+hit*scale,other,'#8268a5',.5)+text(last+15,otherY+4,'其余主表记录')+text(last+15,otherY+25,num(other)+' 条','val','#75549a'),normal||stage==='other');
  svg+=button('master','查看全部主表记录',rect(last,masterY,10,all*scale,'#164d49'),stage!=='miss'&&stage!=='extra');
  svg+=button('unique','由本次索引关联的记录',text(last+15,masterY+17,'由本次索引关联')+text(last+15,masterY+39,num(hit)+' 条','val','#167368'),stage!=='miss'&&stage!=='extra');
  const compact=window.matchMedia('(max-width:700px)').matches;
  $('chart').setAttribute('viewBox',compact?'0 0 336 289':'0 0 1140 310');
  if(compact){
    const block=(key,x,y,t,n,col)=>button(key,stages[key],
      rect(x,y,148,46,stage===key?'#e5f3ef':'#f5f7f6')+rect(x,y,4,46,col)+
      text(x+11,y+18,t,'label')+text(x+11,y+36,n,'val',col));
    const curve=(x,y,z,w,n,col,key)=>button(key,stages[key],
      '<path d="M'+x+' '+y+' C'+x+' '+(y+17)+' '+z+' '+(w-17)+' '+z+' '+w+'" stroke="'+col+'" fill="none" stroke-width="'+(n*0.00014)+'" opacity=".42"/>');
    svg=curve(56,46,81,79,matches,'#188979','hit')+curve(111,46,248,79,outside,'#d37539','miss')+
      curve(56,125,81,159,hit,'#188979','unique')+curve(90,125,248,159,extra,'#788fa6','extra')+
      curve(81,205,67,240,hit,'#188979','unique')+curve(185,264,149,259,other,'#8a68a6','other')+
      block('all',1,0,'公开名录索引',num(total)+' 行','#1d6963')+
      block('hit',1,79,'已按名称关联',num(matches)+' 行','#14877b')+
      block('miss',186,79,'未按名称对上主表',num(outside)+' 行','#af5026')+
      block('unique',1,159,'匹配后去重',num(hit)+' 条','#14877b')+
      block('extra',186,159,'额外来源行',num(extra)+' 行','#526477')+
      block('master',1,240,'主表合计',num(all)+' 条','#1d6963')+
      block('other',186,240,'其余主表记录',num(other)+' 条','#75549a')+
      text(184,17,'点选节点','small')+text(184,35,'查看下方分布与占比','small');
  }
  $('chart').innerHTML=svg;
  $('nodes').innerHTML=Object.entries(stages).map(([k,v])=>'<button data-pick="'+k+'" class="'+(k===stage?'selected':'')+'" aria-pressed="'+(k===stage)+'">'+v+'</button>').join('');
}
function showFlow(){
  draw();
  const {stage,source,tags,host,batch,year}=state;
  const orphan=stage==='miss';
  $('context').className=orphan?'warm':'';
  const data=F.cells.filter(c=>tags.every(t=>c.t[t])&&(host<0||Math.min(c.h,3)===host));
  const copies=c=>source<0?sum(c.r):c.r[source];
  const cells=data.filter(c=>{
    if(stage==='extra')return copies(c)>1;
    if(stage==='other')return !c.h;
    if(source>=0)return c.r[source]>0;
    return stage==='all'||stage==='master'||c.h>0;
  });
  const n=count(cells);
  const bySource=F.groups.map((v,i)=>sum(cells.map(c=>c.r[i]*c.n)));
  const matching=source<0?sum(bySource):bySource[source];
  const missed=stage==='all'&&!tags.length&&host<0?(source<0?outside:F.outside[source]):0;
  const target=count(cells.filter(c=>c.h));
  const selected=source<0?'全部来源':sourceNames[source];
  if(orphan){
    const filtered=F.outsideDetail.filter((r,i)=>(!year||r.year===year)&&(batch<0||i===batch));
    const size=count(filtered),b=F.outsideDetail[batch];
    $('context').innerHTML='<b>'+num(size)+' 行未匹配 · 占全部来源 '+pct(size,total)+'</b>　均来自市人社局 2024 年度稳岗返还公示。没有主表编号，无法推断公司标签或是否在营。';
    const byYear=F.outsideDetail.filter(r=>!year||year===r.year);
    $('left').innerHTML=head('未匹配行按公示批次分布',num(count(byYear))+' 行','按发布日期排列。占比以当前年份内的未匹配行为分母，点击查看原件。')+'<div class="barlist">'+F.outsideDetail.map((v,i)=>!year||year===v.year?bar(v.label,v.n,count(byYear),'data-batch="'+i+'"',i===batch,'#cf7847'):'').join('')+'</div>';
    $('right').innerHTML=head('未匹配记录从哪里来？','1 个网站 · 16 批','当前 '+num(size)+' 行占市、区政务来源的 '+pct(size,raw[2])+'。材料所属年度与公示发布日期分开统计。')+
      [2024,2025].map(y=>bar(y+' 年发布',count(F.outsideDetail.filter(v=>v.year===y)),outside,'data-year="'+y+'"',year===y,'#ce7a4b')).join('')+
      '<div class="rule"></div><h3>'+(b?esc(b.label):'上海市人力资源和社会保障局')+'</h3><div class="counter">'+num(size)+' 行</div><p class="note">占全部未匹配行 '+pct(size,outside)+'。'+(b?'再次点击该批次可取消选择。':'选择左侧任一批次，可核对原始公示。')+'</p>'+
      (b&&b.sourceUrl?'<a href="'+esc(b.sourceUrl)+'" target="_blank" rel="noopener noreferrer">核对该批公示 ↗</a>':'')+
      '<div class="proof">主表标签不适用　·　未匹配可能来自历史名称、不同写法或收录边界。按名称没对上，不能推断企业不存在，也不能把每行当作新公司。</div>';
  }else{
    const topic=[...tags.map(i=>F.tags[i]),...(host>=0?[[ '未关联','单网站','双网站','至少三个网站'][host]]:[])].join(' ∩ ');
    const lead='<b>'+selected+(topic?' · '+topic:'')+'</b>　';
    let msg=stage==='other'?'这些主表记录没有来自本次索引的行，仍有可能具备其他证据。':
      stage==='extra'?'当前关联 '+num(matching)+' 行，按主表编号合并后有 '+num(target)+' 条记录，额外 '+num(matching-target)+' 行。重复行不能单独指派给某一来源。':
      num(matching+missed)+' 行来源中有 '+num(matching)+' 行关联，归并为 '+num(target)+' 条记录。'+(missed?'未匹配 '+num(missed)+' 行。':'');
    if((stage==='master'||stage==='all')&&n>target)msg+=' 另有 '+num(n-target)+' 条未由这些来源关联。';
    if(stage==='extra')msg+=' 标签只统计有重复来源的 '+num(n)+' 条主表记录。';
    $('context').innerHTML=lead+msg;
    const rows=F.groups.map((_,i)=>sum(data.map(c=>c.n*(stage==='extra'?Math.max(0,c.r[i]-1):c.r[i])))+((stage==='all'&&!tags.length&&host<0)?F.outside[i]:0));
    const sourceBars=order.map(i=>bar(short[i],rows[i],sum(rows),'data-source="'+i+'"',source===i,colors[i])).join('');
    const ht=['未关联','1 个网站','2 个网站','3 个及以上网站'];
    const hosts=ht.map((label,h)=>stage==='other'&&h>0||h===0&&(source>=0||!['all','master','other'].includes(stage))?'':bar(label,count(cells.filter(c=>Math.min(3,c.h)===h)),n,'data-host="'+h+'"',host===h)).join('');
    $('left').innerHTML=(stage==='other'?'':(stage==='extra'?head('各来源内部的额外行',num(sum(rows))+' 行','每类来源单独去重，跨类相同编号不计入这里的额外行。点击切换统计范围。'):head('来源行分布',num(sum(rows))+' 行','点击选定一类来源。占比以当前标签和网站数条件下的来源行总数为分母。'))+sourceBars+'<div class="rule"></div>')+
      head('同名记录的网站数',num(n)+' 条','按整份索引的去重网站数分组，转载可能指向同一原件。未关联指本索引无匹配。')+hosts;
    $('right').innerHTML=head(stage==='extra'?'有重复来源的记录标签':'主表标签分布',num(n)+' 条记录','同一条记录可以有多个标签。点击标签取交集，再点取消。')+
      [3,4,1,0,6,2,5,7].map(i=>bar(F.tags[i],count(cells.filter(c=>c.t[i])),n,'data-tag="'+i+'"',tags.includes(i))).join('')+
      '<div class="proof">'+(n?'当前有 '+num(count(cells.filter(c=>c.h>1)))+' 条记录在两个或更多网站出现。':'当前交集为空。取消一项筛选即可扩大范围。')+' 校招材料可能是历史记录，外资线索包含历史投资与代表机构等，均需另核。</div>';
  }
  $('flowNote').innerHTML='上图保留全量刻度，点击流线、节点或下方条形图查看切片。主表按编号计数，分支和历史名称可能重叠。此页为历史汇总，<a href="#directory">可查公司的开放样本</a>单独取自 GLEIF。';
}
$('flow').addEventListener('click',e=>{
  const el=e.target.closest('button,[data-pick]'); if(!el)return;
  const d=el.dataset;
  if(el.id==='reset')state=newState();
  else if(d.pick?.startsWith('j'))state={...newState(),stage:'hit',source:+d.pick.slice(1)};
  else if(d.pick!==undefined&&!d.pick.startsWith('s'))state={...newState(),stage:d.pick};
  else if(d.tag!==undefined){
    const t=+d.tag; state.tags=state.tags.includes(t)?state.tags.filter(x=>x!==t):[...state.tags,t];
  }else if(d.host!==undefined)state.host=state.host===+d.host?-1:+d.host;
  else if(d.batch!==undefined)state.batch=state.batch===+d.batch?-1:+d.batch;
  else if(d.year!==undefined){state.year=state.year===+d.year?0:+d.year;state.batch=-1;}
  else{
    const s=+(d.source??d.pick.slice(1));
    if(['other','miss'].includes(state.stage))state=newState();
    if(state.stage==='master')state.stage='unique';
    state.source=state.source===s?-1:s;
  }
  if(state.source>=0&&state.host===0)state.host=-1;
  const key=Object.keys(d)[0];
  showFlow();
  if(e.detail===0&&key)$('flow').querySelector('[data-'+key+'="'+d[key]+'"]')?.focus({preventScroll:true});
});
$('chart').addEventListener('keydown',e=>{if([' ','Enter'].includes(e.key)){e.preventDefault();e.target.dispatchEvent(new MouseEvent('click',{bubbles:true}));}});
window.matchMedia('(max-width:700px)').addEventListener('change',draw);
