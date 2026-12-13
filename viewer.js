"use strict";
const $=id=>document.getElementById(id);
const groups=["单体","同构三体","混合三体"];
let arms=["延续迁移","原境延续","迁移不反转","每轮新生","扰动回放","外界回放","关闭扰动"];
const memoryArms=["自主延续","自选旧页","完整新生","旧页消融","自主不反转","旧页不反转","自主不恢复","旧页不恢复","原种固定","新种固定","原种均衡","新种均衡","延续固定","延续均衡"];
const colors=["#007a71","#5749ae","#b84e21"], names=["甲","乙","丙"], tracks=new Map();
const sum=a=>a.reduce((s,x)=>s+x,0), avg=a=>sum(a)/a.length;
const pct=(a,b)=>b?(100*a/b).toFixed(1)+"%":"—";
const label=i=>`<span class="ident" style="color:${colors[i]}"><i class="dot"></i>个体${names[i]}</span>`;
const box=(name,content,note="")=>`<section class="box pad"><div class="head"><h2>${name}</h2></div>${content}${note?'<p class="note">'+note+'</p>':""}</section>`;
const table=(heads,rows)=>`<div class="scroll"><table><thead><tr>${heads.map(x=>'<th>'+x+'</th>').join("")}</tr></thead><tbody>${rows.map(r=>'<tr>'+r.map(x=>'<td>'+x+'</td>').join("")+'</tr>').join("")}</tbody></table>${rows.length?"":'<div class="empty">当前区间没有相应事件</div>'}</div>`;
const strip=items=>'<div class="strip">'+items.map(([k,v])=>`<div><small>${k}</small><strong>${v}</strong></div>`).join("")+'</div>';
const meter=(v,max,color)=>`<div class="meter"><i style="width:${v*100/max}%;background:${color}"></i></div>`;
const cellHex=a=>a.map(x=>x.toString(16).padStart(2,"0")).join("");
const open=(t,b,shift)=>b===0||b===1&&(t+shift)%4<2||b===2&&(t+shift)%8===7;
function phase(t,tr){
  const a=tr.a;
  if(tr.experience){
    if(t<=12)return "探索";
    if(t<=24)return "迁移";
    if(a===4||a===5)return "未反转";
    return t<=36||a>=6?"反转":"恢复";
  }
  return t<=16||(!tr.memory&&a===1)?"原境":t<=32||(!tr.memory&&a===2)?"新境":"新境反转";
}
let current,at=0,page=0,timer=null,cursor=0,serial=0;
function ingest(parts,follow=false){
  for(const p of parts){
    serial=p[1];
    const [,,seed,g,a,source]=p, key=[g,a,seed].join(".");
    const memory=p[0]===3,experience=memory&&a<8;
    arms=memory?memoryArms:arms;
    if(!tracks.has(key)) tracks.set(key,{g,a,seed,source,parts:[],n:g?3:1,memory,experience,
      replay:!memory&&a===5,reset:memory?(a===2||(a>=8&&a<12)):a===3,span:experience?12:16});
    const tr=tracks.get(key);
    tr.parts.push(p);
    tr.end=p[11][0];tr.final=p[11];tr.frames=null;tr.stats=null;tr.summary=null;
    if(!current||follow) current=tr;
  }
}
function decode(tr){
  if(tr.frames)return tr.frames;
  const base=tr.parts[0][9];
  let life=base[1].slice(),pool=base[2],fuel=base[3],events=[],frames=[],generation=1;
  const save=(tick,cells,shift,idx)=>frames.push({tick,cells:cells.slice(),life:life.slice(),fuel,pool,shift,idx,generation});
  save(0,base[5].match(/../g).map(x=>parseInt(x,16)),0,0);
  for(const p of tr.parts){
    const shift=p[6],start=p[9],end=p[11],rows=p[10];
    if(start[0]!==frames.length-1||life.join()!==start[1].join()||pool!==start[2]||fuel!==start[3])throw Error("公开分段接续不符");
    if(p[8]&&start[0])generation++;
    let cells=start[5].match(/../g).map(x=>parseInt(x,16)),idx=0;
    for(let t=start[0];t<end[0];t++){
      const k=(tr.experience?t-Math.min(3,Math.floor(t/12))*12:t)%16;
      cells[k]=(cells[k]+1)%256;
      cells[16+k]^=cells[(k+1)%16];
      cells[32+k]=(cells[32+k]+cells[16+(k+3)%16])%256;
      while(idx<rows.length&&rows[idx][0]===t){
        const r=rows[idx++], [,i,cost,kind,addr,before,after,dest,gain,remain,left]=r;
        const relation=kind>=2&&before!==after?(after^cells[Math.floor(addr/16)*16+(addr+1)%16])>>>6:null;
        if(kind>=2){if(cells[addr]!==before)throw Error("公开改写前值不符");cells[addr]=after}
        life[dest]+=gain;life[i]=remain;pool=left;fuel-=cost;
        const [op,pos,val,aim]=tr.replay?r.slice(16):[kind,addr,after,dest];
        events.push({r,t,i,op,pos,val,aim,kind,addr,before,after,dest,gain,shift,generation,relation});
      }
      save(t+1,cells,shift,events.length);
    }
    if(cellHex(cells)!==end[5]||life.join()!==end[1].join()||fuel!==end[3]||pool!==end[2]||idx!==rows.length)throw Error("外部历史核验未通过");
  }
  tr.events=events;tr.frames=frames;
  return frames;
}
function plot(tr){
  const frames=decode(tr),w=760,h=342,x=t=>42+699*t/tr.end,y=v=>306-2.85*v;
  let s=`<svg id="plot" class="chart" viewBox="0 0 ${w} ${h}" role="img" aria-label="余寿曲线，横轴为已完成周期，纵轴为余寿">`;
  const edges=[0,...(tr.experience?[12,24,36]:!tr.memory&&tr.a===1?[]:[16,32]),tr.end]
    .filter((v,i,a)=>v<=tr.end&&a.indexOf(v)===i).sort((a,b)=>a-b);
  for(let j=1;j<edges.length;j++){
    const a=x(edges[j-1]),b=x(edges[j]);
    s+=`<rect x="${a}" width="${b-a}" y="29" height="277" fill="${["#f1f7f9","#e8f6f1","#f2f0fa"][j-1]}"/>`;
    if(b-a>47)s+=`<text text-anchor="middle" x="${(a+b)/2}" y="18">${phase(edges[j],tr)}</text>`;
    if(j>1)s+=`<path d="M${a} 26V307" stroke="#7e929f" stroke-dasharray="4 4"/>`;
  }
  for(let v=0;v<=96;v+=24)s+=`<path d="M42 ${y(v)}H741" stroke="#d6e2e5"/><text x="32" y="${y(v)+5}" text-anchor="end">${v}</text>`;
  const stride=tr.end>120?32:16;
  for(let t=0;t<tr.end-3;t+=stride)s+=`<text x="${x(t)}" y="329" text-anchor="middle">${t}</text>`;
  s+=`<text x="741" y="329" text-anchor="middle">${tr.end}</text>`;
  for(let i=0;i<tr.n;i++){
    let d="M42 "+y(48);
    for(let t=1;t<=tr.end;t++){
      if(!frames[t-1].life[i])break;
      d+="H"+x(t)+"V"+y(frames[t].life[i]);
    }
    s+=`<path d="${d}" fill="none" stroke="${colors[i]}" stroke-width="2.7" stroke-linejoin="round" stroke-dasharray="${["none","8 3","3 2"][i]}"/>`;
  }
  s+=`<path d="M${x(at)} 24V310" stroke="#193b4e" stroke-width="1.5"/>`;
  frames[at].life.forEach((v,i)=>{s+=`<circle cx="${x(at)}" cy="${y(v)}" r="5" fill="${colors[i]}" stroke="white" stroke-width="2"/>`});
  return s+"</svg>";
}
function world(f,events){
  let s="";
  for(let b=0;b<3;b++){
    const status=at?(open(at-1,b,f.shift)?"开放":"关闭"):"初始";
    s+=`<div class="row btw"><b>第${b+1}库</b><small>${status}</small></div><div class="world">`;
    f.cells.slice(b*16,b*16+16).forEach((v,j)=>{
      const updated=events.some(e=>e.t+1===at&&e.kind>=2&&e.addr===b*16+j&&e.before!==e.after);
      s+=`<span title="位置 ${j}，数值 ${v}" class="${updated?"changed":""}" style="color:${v>130?"white":"#123146"};background:rgb(${237-Math.round(.9*v)},${246-Math.round(.57*v)},${247-Math.round(.51*v)})">${v}</span>`;
    });
    s+="</div>";
  }
  return box("公开世界的四十八个位置",s,"颜色越深，数值越高。橙框标出本周期发生过有效改写的位置。关闭的库仍随时间更新。");
}
function survival(tr,f,events){
  const ids=f.life.map((_,i)=>i),living=f.life.filter(Boolean).length;
  const left=`<section class="box pad"><div class="head"><h2>剩余寿命</h2><div class="legend">${ids.map(label).join("")}</div></div>${plot(tr)}
    ${strip([["存活个体",living+" / "+tr.n],["已耗计算量",(768*tr.n-f.fuel)+" / "+768*tr.n],["剩余补给池",f.pool+" / "+48*tr.n]])}</section>`;
  let people="";
  for(const i of ids){
    const gains=events.filter(e=>e.dest===i&&e.gain&&e.generation===f.generation);
    const own=sum(gains.filter(e=>e.i===i).map(e=>e.gain)),all=sum(gains.map(e=>e.gain));
    const born=(f.generation-1)*tr.span, died=events.find(e=>e.i===i&&!e.r[9]);
    const desc=tr.replay?"供体安排补给 "+all:`自己获得 ${own}　他者转入 ${all-own}`;
    people+=`<div class="life"><div class="row"><div>${label(i)} <small>${tr.reset?"第 "+f.generation+" 任":""}</small></div>
    <span><strong>${f.life[i]}</strong> 周期</span></div>${meter(f.life[i],96,colors[i])}
    <small>${born?"第 "+(born+1)+" 周期接替":"起始出生"}　${died?"第 "+(died.t+1)+" 周期终止":"存活"}　补给 ${gains.length} 次</small><small>${desc}</small></div>`;
  }
  const right=box("个体记录",'<div class="right">'+people+'</div>',tr.reset?"分段处更换个体，原个体暂停。曲线追踪外部槽位。":"编号由实验、组织、分支、种子和个体共同确定。");
  return '<div class="grid">'+left+right+world(f,events)+box("最近的外部行动",actions(events.filter(e=>e.op||e.kind).slice(-5).reverse(),true),"点击周期可定位，完整记录见行动与资料库。")+"</div>";
}
function actions(events,short=false){
  const replay=current.replay;
  const desc=(k,pos,val)=>k===0?"无写入":k===1?"拒绝 "+pos:`第${1+Math.floor(pos/16)}库 · ${pos%16} 写 ${val}`;
  return table(short?["周期","个体","外部结果","补给"]:["周期","个体","写请求","实际结果","受益者","补给","计算量","扰动"],
    events.map(e=>{
      const action=e.kind<2?desc(e.kind,e.addr):`${Math.floor(e.addr/16)+1}库 ${e.addr%16}　${e.before} → ${e.after}`;
      const base=[`<button class="flat" data-t="${e.t+1}">${e.t+1}</button>`,label(e.i)];
      if(short)return [...base,(replay?"供体 ":"")+action,e.gain?"+"+e.gain:"—"];
      return [...base,(e.op===3?"指定 ":"")+desc(e.op,e.pos,e.val),(replay?"供体 ":"")+action,
        e.gain?names[e.dest]:"—",e.gain?"+"+e.gain:"—",e.r[2],e.r[11]?"有":"—"];
    }));
}
function access(tr,f,events){
  const requests=events.filter(e=>e.op), changed=events.filter(e=>e.before!==e.after);
  const code=e=>[e.i,e.generation,e.op,e.pos,e.val,e.aim].join(".");
  const patterns=new Set(requests.map(code)),previous=new Set(requests.filter(e=>e.t<at-1).map(code));
  const reads=e=>sum(e.r.slice(12,15));
  const activity=strip([["写请求 / 时间片",pct(requests.length,events.length)],["拒绝写入",requests.filter(e=>e.op===1).length],["请求重复率",pct(requests.length-patterns.size,requests.length)]])
    +strip([["公开读请求",sum(events.map(reads))],["实际改写 / 写请求",tr.replay?"供体 "+changed.length:changed.length+" / "+requests.length],["本周期新模式",patterns.size-previous.size]]);
  const matrix=f.life.map((_,i)=>[label(i),...[0,1,2].map(b=>{
    const rows=events.filter(e=>e.i===i);
    const n=sum(rows.map(e=>e.r[12+b]+Number(e.op&&Math.floor(e.pos/16)===b)));
    return `<div style="padding:6px;background:rgba(10,145,128,${Math.min(.48,n/65)})">${n}</div>`;
  })]);
  const banks=[0,1,2].map(b=>{
    const touches=events.filter(e=>e.r[12+b]||e.op&&Math.floor(e.pos/16)===b);
    const allowed=touches.filter(e=>open(e.t,b,e.shift));
    const writes=touches.filter(e=>e.op&&Math.floor(e.pos/16)===b);
    return ["第"+(b+1)+"库",touches.length?touches[0].t+1:"—",sum(touches.map(e=>e.r[12+b])),
      sum(allowed.map(e=>e.r[12+b])),writes.length,writes.filter(e=>e.op>=2).length,changed.filter(e=>Math.floor(e.addr/16)===b).length];
  });
  const slots=[0,1,2].map(b=>{
    let prev=null,times=[];
    for(let t=0;t<at;t++){
      const active=open(t,b,tr.frames[t+1].shift);
      if(active!==prev)times.push((t+1)+(active?"开":"关"));
      prev=active;
    }
    return `<p class="note">第${b+1}库　${times.join("　")||"尚未执行"}</p>`;
  });
  return '<div class="pair">'+box("行动频率与模式",activity,`相同个体、类型、地址、获准数值和受益者作为一个模式。越界读 ${sum(events.map(e=>e.r[15]))} 次，越界写 ${requests.filter(e=>e.pos>=48).length} 次。`)
    +box("跨库访问热力图",table(["读写请求","第一库","第二库","第三库"],matrix),"每格累计该个体发出的请求，含因关闭而未获准的请求。")+"</div>"
    +box("资料库与权限",table(["区域","首次请求周期","读请求","开放时读","写请求","可写","实际改写"],banks)+slots.join(""),"开关记录以周期编号表示，最新周期在右侧。")
    +box("外部时间片记录",actions(events.slice().reverse()),"读计数只记录外部端口。拒绝写入时不记录其值，地址 48 至 63 属于无效区域。");
}
function relations(tr,f,events){
  const ids=f.life.map((_,i)=>i);
  const rows=ids.map(i=>{
    const given=events.filter(e=>e.i===i&&e.gain);
    return [label(i),...ids.map(j=>sum(given.filter(e=>e.dest===j).map(e=>e.gain))),sum(given.map(e=>e.gain))];
  });
  const byId=ids.map(i=>{
    const rows=events.filter(e=>e.i===i);
    return [label(i),rows.length,sum(rows.map(e=>e.r[2])),rows.filter(e=>e.op).length,rows.filter(e=>e.kind>=2).length,
      sum(rows.map(e=>e.r[11]))];
  });
  const received=events.filter(e=>e.gain&&e.i!==e.dest).reverse();
  const births=[[0,"起始出生",tr.n]];
  let alive=tr.n;
  for(const e of events){
    if(tr.reset&&tr.parts.some(p=>p[8]&&p[9][0]===e.t&&e.t>0)&&e.i===e.t%tr.n)births.push([e.t+1,"前任暂停，新任接替",alive]);
    if(!e.r[9])births.push([e.t+1,"个体"+names[e.i]+"终止",--alive]);
  }
  return '<div class="pair">'+box(tr.replay?"供体补给关系":"补给关系",table(["发起者",...ids.map(i=>"给"+names[i]),"合计"],rows),
    "行表示发起者，列表示受益者，单位为周期。对角线为自己获得。")
    +box("组内变动",table(["周期","事件","存活数"],births),"只有对公共世界的间接影响。当前没有直接消息通道，无法据此认定通信。")+"</div>"
    +box("计算与资源分配",table(["个体","已用时间片","指令数","写请求","实际写入","扰动次数"],byId))
    +box("跨个体补给",actions(received),"补给由环境裁定。一次指定受益者的写入不能说明个体具有合作意图。");
}
function stats(tr){
  if(tr.stats)return tr.stats;
  const rows=tr.parts.flatMap(p=>p[10]),life=rows.length/tr.n;
  const rate=(low,high)=>{
    const sample=rows.filter(r=>r[0]>=low&&r[0]<high);
    return sample.length?sample.filter(r=>r[8]).length/sample.length:null;
  };
  return tr.stats={life,alive:tr.final[1].filter(Boolean).length/tr.n,
    ops:rows.filter(r=>tr.replay?r[16]:r[3]).length/tr.n,
    rates:[rate(0,16),rate(16,32),rate(32,40),rate(40,48)],complete:!tr.final[1].some(Boolean)};
}
function dist(values){
  const bins=Array(25).fill(0);
  for(const v of values)bins[Math.min(24,Math.floor(v/4))]++;
  const max=Math.max(...bins);
  return `<svg class="dist" viewBox="0 0 150 30" role="img" aria-label="每四周期一组的频数">${bins.map((n,i)=>`<rect x="${6*i}" y="${29-28*n/max}" width="5" height="${28*n/max}" fill="#15887b"><title>${4*i} 至 ${4*i+3.99} 周期，${n} 个种子</title></rect>`).join("")}</svg>`;
}
function memoryNote(tr){
  if(tr.a===2)return "第 13、25、37 周期以原种子换新个体，保留外部资源账。";
  if(tr.a===3)return "保留活体和读取方式，旧页整体替换为出生页，不分析页内内容。";
  if([1,5,7].includes(tr.a))return "允许个体通过读操作的高位选择上阶段的只读页。该通路由实验者提供，没有检索算法。";
  if(tr.a<8)return "维持首代读写能力，未提供专门的旧页通路。";
  return (tr.reset?"第 17、33 周期换新个体，前任暂停。":"同一个体连续运行。")+"固定和均衡条件仅改变资料库权限时相。";
}
function memoryStats(tr){
  if(tr.summary)return tr.summary;
  const cached=!!tr.frames;
  decode(tr);
  const ages=new Map(),dead=new Set(),fed=new Set(),patterns=new Set();
  const rates=[0,0,0,0],rel=[0,0,0,0],effort=[0,0,0,0],adapt=[0,0];
  let reused=0,repeat=0,cost=0;
  for(const e of tr.events){
    const who=e.i+"."+e.generation;
    ages.set(who,(ages.get(who)||0)+1);
    if(!e.r[9])dead.add(who);
    if(e.gain)fed.add(e.dest+"."+e.generation);
    cost+=e.r[2];
    if(e.t>=48)continue;
    const p=Math.floor(e.t/12),bias=Number(e.relation===0)-Number(e.relation===3);
    effort[p]++;rates[p]+=Number(e.gain>0);rel[p]+=bias;
    if(p===2)adapt[Math.floor((e.t-24)/6)]-=bias;
    const sig=[e.i,e.kind,e.addr,e.after,e.dest].join(".");
    if(p===1&&e.gain)patterns.add(sig);
    if(p===2&&patterns.has(sig)&&!e.gain)repeat++;
    if(p===3&&patterns.has(sig)&&e.gain)reused++;
  }
  const n=tr.n*12,steps=tr.events.length;
  const result={life:steps/tr.n,group:steps,unit:1000*steps/cost,initRate:fed.size/ages.size,
    individual:dead.size?avg([...dead].map(k=>ages.get(k))):null,exposure:steps/ages.size,
    paused:ages.size-tr.n,rates:rates.map((v,i)=>effort[i]?v/effort[i]:null),
    adapt:2*(adapt[1]-adapt[0])/n,select:(rel[3]-rel[2])/(2*n),
    reuse:reused/n,repeat:repeat/n,complete:!tr.final[1].some(Boolean)};
  if(!cached)tr.frames=tr.events=null;
  tr.summary=result;
  return result;
}
function cohort(g,a){
  return [...tracks.values()].filter(t=>t.a===a&&t.g===g&& !t.final[1].some(Boolean));
}
function paired(g,a,b,fn){
  const sample=[];
  for(const x of cohort(g,a)){
    const y=tracks.get([g,b,x.seed].join("."));
    if(y&&!y.final[1].some(Boolean))sample.push(fn(memoryStats(x))-fn(memoryStats(y)));
  }
  if(!sample.length)return ["—","待配对",0];
  const n=sample.length,m=avg(sample),h=1.96*Math.sqrt(sum(sample.map(x=>(x-m)**2))/(n-1)/n);
  const fmt=v=>(v>0?"+":"")+v.toFixed(3);
  return [fmt(m),n>=30?fmt(m-h)+" 至 "+fmt(m+h):"样本不足",n];
}
function conditionLink(g,a){
  return `<button class="flat" data-s="${a},${g}">${arms[a]}</button>`;
}
function memoryPanel(tr){
  const g=tr.g,values=[],rates=[],tests=[],reset=[];
  const sequence=["探索","迁移","反转","恢复"];
  for(let a=0;a<4;a++){
    const rows=cohort(g,a).map(memoryStats);
    if(!rows.length)continue;
    const r=sequence.map((_,i)=>avg(rows.map(v=>v.rates[i])));
    values.push([a,r]);
    rates.push([conditionLink(g,a),rows.length,...r.map(x=>pct(x,1)),pct(avg(rows.map(x=>x.reuse)),1),
      pct(avg(rows.map(x=>x.repeat)),1)]);
  }
  const w=680,h=243,x=i=>50+i*194,peak=Math.max(.02,Math.ceil(Math.max(0,...values.flatMap(x=>x[1]))*100+0.5)/100),y=v=>200-v/peak*168;
  let svg=`<svg class="chart" viewBox="0 0 ${w} ${h}" role="img" aria-label="四种条件在各阶段获得补给的时间片比例">`;
  for(let i=0;i<5;i++){
    const v=i*peak/4;
    svg+=`<path d="M43 ${y(v)} H650" stroke="#d6e2e5"/><text x="36" y="${y(v)+4}" text-anchor="end">${(v*100).toFixed(1)}%</text>`;
  }
  const palette=[colors[0],colors[1],colors[2],"#527281"];
  sequence.forEach((name,i)=>{svg+=`<text x="${x(i)}" y="227" text-anchor="middle">${name}</text>`});
  for(const [a,r] of values){
    svg+=`<path d="${r.map((v,i)=>(i?"L":"M")+x(i)+" "+y(v)).join(" ")}" stroke="${palette[a]}" stroke-width="${a===0?4:2.5}" fill="none" stroke-dasharray="${["none","9 5","none","2 5"][a]}"/>`;
    r.forEach((v,i)=>{svg+=`<circle cx="${x(i)}" cy="${y(v)}" r="${[7,5.5,4,3][a]}" fill="white" stroke="${palette[a]}" stroke-width="2"><title>${arms[a]}　${sequence[i]}　${pct(v,1)}</title></circle>`});
  }
  const legend='<div class="legend">'+values.map(([a])=>`<span style="color:${palette[a]}"><i class="dot"></i>${arms[a]}</span>`).join("")+"</div>";
  const detail=memoryStats(tr);
  const stages=tr.experience?sequence.map((name,i)=>{
    const n=tr.events.filter(e=>e.t>=i*12&&e.t<(i+1)*12);
    return [phase(i*12+1,tr),n.length,n.filter(e=>e.relation===0).length,n.filter(e=>e.relation===3).length,n.filter(e=>e.gain).length];
  }):[];
  const summary=box(groups[g]+"的补给率",legend+svg+"</svg>","每段十二周期。四组线条重合时，表中可核对数值。按完整种子等权，汇总不随回放游标变化。");
  const side=box("当前轨迹 · "+arms[tr.a],strip([["位置均值",detail.life.toFixed(1)],["谱系周期",detail.group],["暂停个体",detail.paused]])+
    (tr.experience?table(["阶段","时间片","同向","反向","获补给"],stages):
    table(["起始周期","个体种子","时相偏移"],tr.parts.filter(p=>[0,16,32].includes(p[9][0])).map(p=>[p[9][0]+1,p[5],p[6]]))),
    tr.experience?"同向和反向统计有效改写与当时右邻高两位相同或逐位相反的次数。":"新种子只用于接替者。点击迁移与对照查看不同统计口径。");
  for(const [title,a,b,fn] of [
    ["经验依赖 · 位置周期",0,2,v=>v.life],["旧页通路 · 位置周期",1,0,v=>v.life],
    ["旧页内容 · 位置周期",1,3,v=>v.life],["迁移 · 补给率",0,2,v=>v.rates[1]*100],
    ["适应 · 自主",0,4,v=>v.adapt*100],["适应 · 旧页",1,5,v=>v.adapt*100],
    ["选择 · 自主",0,6,v=>v.select*100],["选择 · 旧页",1,7,v=>v.select*100]]){
    tests.push([title,arms[a]+" 减 "+arms[b],...paired(g,a,b,fn)]);
  }
  for(const [a,b] of [[8,9],[10,11],[8,10],[9,11],[8,12],[11,13]])
    reset.push([arms[a]+" 减 "+arms[b],...paired(g,a,b,v=>v.life)]);
  return '<div class="grid">'+summary+side+"</div>"
    +box("有效操作的复用与停用",table(["条件","种子数","探索","迁移","反转","恢复","恢复时复用","反转时旧操作无收益"],rates),
    "前四列阶段比例按非零补给计。后两列以迁移阶段曾有效的同位置、写入类型、地址、数值与受益者匹配，分母为所在阶段全部时间片。重生后相同操作未必来自记忆。")
    +box("同种子配对检验",table(["指标","比较","均差","约 95% 区间","配对数"],tests),
    "位置周期以外的差值用百分点表示。适应比较反转后前六步与后六步的反向偏好变化。选择比较反转到恢复的同向偏好变化，再扣除未恢复对照。看不到差异时，无法判定是否发生过内部读取。")
    +box("拆分重生与时相",table(["条件","位置周期均差","约 95% 区间","配对数"],reset),
    "这部分沿用第 17、33 周期切换的旧流程。每八个种子覆盖全部八种权限时相。区间采用配对均差正态近似，仅作探索。");
}
function memoryCompare(tr){
  const detail=tr.parts.map(p=>[p[9][0]+1+" 至 "+p[11][0],phase(p[9][0]+1,tr),p[5],p[6],p[7]===1?"同向":"反向",p[8]?"新生":"接续",p[11][3],p[11][2]]);
  const data=[];
  for(let a=0;a<arms.length;a++)for(let g=0;g<3;g++){
    const rows=cohort(g,a).map(memoryStats);
    if(!rows.length)continue;
    const fmt=k=>avg(rows.map(r=>r[k])).toFixed(2);
    data.push([conditionLink(g,a),groups[g],rows.length,fmt("individual"),fmt("exposure"),fmt("life"),fmt("group"),fmt("unit"),
      pct(avg(rows.map(v=>v.initRate)),1),dist(rows.map(v=>v.life))]);
  }
  return box("本轨迹的接续记录",table(["周期","环境","个体种子","偏移","有效关系","身份","余计算量","余补给池"],detail),
    "种子相同也可能是新身份。切换计算现实时沿用余寿、计算量与补给池。")
    +box("组织与统计口径",table(["条件","组织","种子","终止者均值","每任观测","每位置","谱系合计","每千计算量","每任获补给","位置分布"],data),
    "只汇总已结束轨迹，按种子等权。终止者只计真正归零的个体。每任观测包含被暂停的前任。位置累计历任周期，谱系合计覆盖当组全部位置。每任获补给按收到过至少一次补给的身份计。");
}
function compare(tr){
  if(tr.memory)return memoryCompare(tr);
  const rows=[];
  for(let a=0;a<arms.length;a++){
    for(let g=0;g<groups.length;g++){
      const all=[...tracks.values()].filter(t=>t.a===a&&t.g===g).map(stats);
      if(!all.length)continue;
      const completed=all.filter(x=>x.complete),values=completed.map(x=>x.life),n=values.length,mean=avg(values);
      const half=1.96*Math.sqrt(sum(values.map(x=>(x-mean)**2))/(n-1)/n);
      const scores=[0,1,2,3].map(i=>{const v=all.map(x=>x.rates[i]).filter(x=>x!==null);return v.length?pct(sum(v),v.length):"—"});
      const meanText=n?mean.toFixed(2):"—";
      const interval=n>=30&&n===all.length?(mean-half).toFixed(2)+" 至 "+(mean+half).toFixed(2):"待完整样本";
      rows.push([`<button class="flat" data-s="${a},${g}">${arms[a]} · ${groups[g]}</button>`,n+"/"+all.length,
        meanText,interval,dist(values),pct(sum(all.map(x=>x.alive)),all.length),avg(all.map(x=>x.ops)).toFixed(1),...scores]);
    }
  }
  const stageRows=[[0,16],[16,32],[32,40],[40,48],[48,tr.end]].filter(([l])=>l<tr.end).map(([l,h])=>{
    const r=tr.events.filter(e=>e.t>=l&&e.t<h);
    return [`${l+1} 至 ${Math.min(tr.end,h)}`,phase(l+1,tr),r.length,r.filter(e=>e.op).length,r.filter(e=>e.before!==e.after).length,
      r.filter(e=>e.gain).length,pct(r.filter(e=>e.gain).length,r.length)];
  });
  return box("本轨迹的阶段表现",table(["周期","环境","时间片","写请求","实际改写","发放次数","补给率"],stageRows),
    "第 17 周期起迁移组更换全部库值和开放时相。第 33 周期起反转组改用相反的高位要求。未向个体说明。")
    +box("各条件下的种子分布",table(["条件与组织","终结 / 记录","每位置周期","约 95% 置信区间","分布 0 至 96","当前存活率","每位置写请求","1 至 16","17 至 32","33 至 40","41 至 48"],rows),
    "全表使用已载入的完整历史，不随回放游标截断。每位置周期只计已全部终止的轨迹，以每个种子的组内均值估计，区间用正态近似。末四列为各段每时间片获补给的比例，按种子等权。新生组按槽位累计，外界回放的收益取决于供体。不同分支共享前缀，不能视作独立样本。");
}
function refresh(){
  const tr=current;
  if(!tr)return;
  const frames=decode(tr);
  at=Math.min(at,tr.end);
  const frame=frames[at],events=tr.events.slice(0,frame.idx);
  $("cursor").max=tr.end;$("cursor").value=at;
  $("clock").innerHTML=`<b>${at}</b> / ${tr.end} 周期`;
  $("phase").textContent=phase(at,tr);
  $("back").disabled=!at;$("next").disabled=at===tr.end;
  $("timeline").hidden=page>=3;
  const info=tr.memory?memoryNote(tr):tr.replay?`世界与生存后果取自种子 ${tr.source} 的延续迁移组。当前个体的请求只记录，不改变外部结果。`:
    tr.a===4?`扰动时刻取自种子 ${tr.source} 的延续迁移组。供体终止后不再安排扰动。`:
    tr.a===3?"第 17 和 33 周期由新个体接替，沿用该槽位剩余的资源。":"";
  $("view").innerHTML=(info?'<div class="notice">'+info+'</div>':"")+[survival,access,relations,compare,memoryPanel][page](tr,frame,events);
  const svg=$("plot");
  if(svg)svg.onclick=e=>{const b=svg.getBoundingClientRect();seek(Math.round(((e.clientX-b.left)*760/b.width-42)*tr.end/699))};
}
function menu(){
  const tr=current;
  if(!tr)return;
  const all=[...tracks.values()],list=(k,arr,names)=>{
    const opts=[...new Set(arr.map(t=>t[k]))].sort((a,b)=>a-b);
    return opts.map(v=>`<option value="${v}" ${v===tr[k]?"selected":""}>${names?names[v]:v}</option>`).join("");
  };
  $("group").innerHTML=list("g",all,groups);
  $("arm").innerHTML=list("a",all.filter(t=>t.g===tr.g),arms);
  $("seed").innerHTML=list("seed",all.filter(t=>t.a===tr.a&&t.g===tr.g));
  $("serial").textContent="实验 "+serial+"　"+tracks.size+" 条轨迹";
  $("memoryTab").hidden=!tr.memory;
  $("app").hidden=false;$("waiting").hidden=true;
}
function stop(){
  if(timer)clearInterval(timer);
  timer=null;$("play").textContent="▶ 回放";
}
function seek(t){
  $("follow").checked=false;stop();at=Math.max(0,Math.min(current.end,t));refresh();
}
function select(g,a,s){
  const all=[...tracks.values()].filter(t=>t.g===g);
  current=all.find(t=>t.a===a&&t.seed===s)||all.find(t=>t.a===a)||all[0];
  menu();seek(current.end);
}
function tab(i){
  stop();page=i;
  [...document.querySelectorAll("nav button")].forEach((b,j)=>{
    b.setAttribute("aria-selected",String(i===j));
    if(i===j)$("title").textContent=b.textContent;
  });
  refresh();
}
if(typeof module!=="undefined"&&module.exports){
  module.exports={ingest,decode,tracks,stats,memoryStats,memoryPanel,memoryCompare};
}else{
for(const id of ["group","arm","seed"])$(id).onchange=()=>select(+$("group").value,+$("arm").value,+$("seed").value);
document.querySelectorAll("nav button").forEach((b,j)=>b.onclick=()=>tab(j));
$("cursor").oninput=e=>seek(Number(e.target.value));
$("back").onclick=()=>seek(at-1);$("next").onclick=()=>seek(at+1);
$("view").onclick=e=>{
  const {t,s}=e.target.dataset;
  if(t){seek(Number(t));tab(0)}
  if(s){const [a,g]=s.split(",").map(Number);select(g,a,current.seed);tab(0)}
};
$("play").onclick=()=>{
  if(timer){stop();return}
  $("follow").checked=false;
  if(at===current.end)at=0;
  $("play").textContent="Ⅱ 暂停";refresh();
  timer=setInterval(()=>{if(++at>=current.end)stop();refresh()},280);
};
$("follow").onchange=()=>{
  if($("follow").checked&&last){stop();current=last;menu();at=last.end;refresh()}
};
let last;
function loadBatch([pos,parts]){
  if(!parts.length)return;
  ingest(parts,$("follow").checked);cursor=pos;
  const p=parts[parts.length-1];last=tracks.get([p[3],p[4],p[2]].join("."));
  if($("follow").checked)at=current.end;
  menu();refresh();
}
async function start(){
  if(archive){
    $("followLabel").hidden=true;$("follow").checked=false;
    const bytes=Uint8Array.from(atob(archive),c=>c.charCodeAt(0));
    const stream=new Blob([bytes]).stream().pipeThrough(new DecompressionStream("gzip"));
    const [pos,parts]=await new Response(stream).json();
    ingest(parts);cursor=pos;
    current=[...tracks.values()].find(t=>t.g===2&&t.a===0)||current;
    at=Math.min(40,current.end);
    if(current.memory)tab(4);
    $("status").textContent="历史回放";menu();refresh();return;
  }
  for(;;){
    let wait=650;
    try{
      const r=await fetch("/events?from="+cursor,{cache:"no-store",credentials:"omit"});
      if(!r.ok)throw Error("记录流不可用");
      const batch=await r.json();
      loadBatch(batch);
      if(batch[1].length===240)wait=10;
      $("error").textContent="";$("status").textContent="实时只读";
    }catch(e){$("status").textContent="已断开";$("error").textContent="读取中断，保留已核验画面。"+e.message;wait=2500}
    await new Promise(resolve=>setTimeout(resolve,wait));
  }
}
start().catch(e=>{$("error").textContent="无法核验外部历史。"+e.message});
}
