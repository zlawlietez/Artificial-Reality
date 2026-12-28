"""额外独立样本。固定发送方，给所有接收者做只留时点对照，并复核经过父代的影响。"""
import argparse
from collections import Counter
from hashlib import sha256
import json

from audit import require
import exchange as ex
from isolate import ROOT
import modules as m
from module_detail import identity, simplify
import module_transfer as mt
from paired_results import DEST, joint, paired, save
import protocol as pr

TAG="展示复核"
PATHS=("本代两向","撤掉父代的纵向输入","撤掉父代的同代输入")


def timing(lesson):
    return m.Lesson(up=simplify(lesson.up,1,0),across=simplify(lesson.across,1,0))


def compare(a,b,c,d):
    # 原信号与只留时点的两侧均使用相同子代、相同世界、相同匿名映射。
    x,y,z,w=(identity(r[0]) for r in (a,b,c,d))
    stats=Counter(位置=1,材料不同=int(a[1]!=b[1]),遮掉编号类别有改动=int(a[1]!=c[1] or b[1]!=d[1]),
                  仅时点材料不同=int(c[1]!=d[1]),
                  完整换址差=a[2]-b[2],时点换址差=c[2]-d[2],
                  完整寿命差=len(a[0])-len(b[0]),时点寿命差=len(c[0])-len(d[0]))
    for i,key in enumerate(("请求","调用")):
        active=x[i]!=y[i]
        stats[key+"有别"]=int(active)
        stats[key+"仅时点有别"]=int(z[i]!=w[i])
        stats[key+"仅时点仍原样"]=int(active and x[i]==z[i] and y[i]==w[i])
        stats[key+"仅时点才出现"]=int(not active and z[i]!=w[i])
        stats[key+"完整与仅时点不同"]=int(x[i]!=z[i])
    return stats


def walk(seed,evaluate,verify=False):
    counts=[Counter() for _ in PATHS]
    prev={}
    for g in range(8):
        cache={}
        def get(i,lesson):
            if (i,lesson) not in cache:
                rows=evaluate(g,i,lesson)
                require(not any(lesson.content),"意外混入行为内容")
                if (i,m.Lesson()) in cache:
                    require(rows[:12]==cache[i,m.Lesson()][0][:12],"前十二步不一致")
                hits=0
                if verify:
                    hits=sum(m.audit(seed,g,i,m.FREE,rows)[-1][36:48])
                cache[i,lesson]=rows,lesson,hits
            return cache[i,lesson]

        solo=[get(i,m.Lesson()) for i in range(4)]
        current={}
        for i in range(4):
            across=mt.offer(solo[(i-1)%4][0],0)
            up=prev[i,0] if g else m.EMPTY
            actual=m.Lesson(up=up,across=across)
            full=get(i,actual)
            if g:
                only=get(i,timing(actual))
                if verify:
                    counts[0].update(compare(full,solo[i],only,solo[i]))
            if g>=2:
                for j in (1,2):
                    contrast=m.Lesson(up=prev[i,j],across=across)
                    other=get(i,contrast)
                    reduced=get(i,timing(contrast))
                    if verify:
                        counts[j].update(compare(full,other,only,reduced))
            if g<7:
                current[i,0]=mt.offer(full[0],24)
                if g:
                    current[i,1]=mt.offer(get(i,m.Lesson(across=across))[0],24)
                    current[i,2]=mt.offer(get(i,m.Lesson(up=up))[0],24)
        prev=current
    return counts


def sample(img,seed):
    results=[]
    def evaluate(g,i,lesson):
        rows=pr.pair(m.trial,img,11,seed,g,i,m.FREE,lesson)
        results.append([g,i,rows])
        return rows
    walk(seed,evaluate)
    return results


def audit(seed,entries):
    values=iter(entries)
    def evaluate(g,i,lesson):
        group,lane,rows=next(values)
        require(group==g and i==lane,"复核顺序错误")
        lesson.tape(g)
        return rows
    result=walk(seed,evaluate,True)
    require(next(values,None) is None,"复核记录多余")
    require([r["位置"] for r in result]==[28,24,24],"代际计数不符")
    return result


def run(series,start,count,workers):
    require(0<series<2**32 and 1<=count<=4096 and 1<=workers<=4 and
            0<=start<start+count<=2**27,"批次参数错误")
    img=m.images()
    folder=ROOT/"runs"/f"{TAG}-{series}"
    folder.mkdir(parents=True,exist_ok=False)
    digest=sha256()
    pending=folder/"核对中.jsonl"
    pairs=ticks=0
    with pending.open("xb") as dest:
        for j,(seed,entries) in enumerate(pr.samples(start,count,img,sample,workers),1):
            require(32<=len(entries)<=224,"分支数错误")
            pairs+=len(entries)
            ticks+=sum(len(r) for _,_,r in entries)
            data=json.dumps([seed,entries],separators=(",",":")).encode("ascii")+b"\n"
            dest.write(data)
            digest.update(data)
            if j%64==0:
                print(TAG,series,j,count,flush=True)
    pending.rename(folder/"外部事件.jsonl")
    info=dict(起始种子=start,种子数=count,配对轨迹=pairs,配对周期=ticks,事件摘要=digest.hexdigest(),
              映像摘要=[sha256(v).hexdigest() for v in img])
    (folder/"核对记录.json").write_text(json.dumps(info,ensure_ascii=False,indent=2),encoding="utf8")
    print(series,pairs,ticks,info["事件摘要"])


def analyze(series):
    images=[sha256(v).hexdigest() for v in m.images()]
    batches,seen=[],set()
    for n in series:
        root=ROOT/"runs"/f"{TAG}-{n}"
        info=json.loads((root/"核对记录.json").read_text(encoding="utf8"))
        require(info["映像摘要"]==images,"复核映像不符")
        digest=sha256()
        cases=[]
        pairs=ticks=0
        with (root/"外部事件.jsonl").open("rb") as src:
            first,count=info["起始种子"],info["种子数"]
            require(1<=count<=4096 and 0<=first<first+count<=2**27,"复核范围错误")
            for expected in range(first,first+count):
                line=src.readline(224*12288)
                require(line.endswith(b"\n"),"日志被截断")
                digest.update(line)
                seed,entries=json.loads(line)
                require(seed==expected and seed not in seen and 32<=len(entries)<=224,
                        "复核缺失或重复")
                seen.add(seed)
                cases.append(audit(seed,entries))
                pairs+=len(entries)
                ticks+=sum(len(r) for _,_,r in entries)
            require(not src.read(1) and (pairs,ticks,digest.hexdigest())==
                    (info["配对轨迹"],info["配对周期"],info["事件摘要"]),"完整性检查失败")
        batches.append((n,cases))
        print(n,pairs,ticks,digest.hexdigest(),flush=True)
    batches.append(("合并",[r for _,cases in batches for r in cases]))
    totals,contrasts=[],[]
    for n,cases in batches:
        for j,name in enumerate(PATHS):
            data=[r[j] for r in cases]
            meta=dict(批次=n,来源=name,群落数=len(data))
            totals.append(dict(**meta,**joint(data)))
            for key in ("换址差","寿命差"):
                for a,b in (("完整",None),("时点",None),("完整","时点")):
                    diff=[(r[a+key]-(r[b+key] if b else 0))/r["位置"] for r in data]
                    contrasts.append(dict(**meta,指标=key,条件=a,对照=b or "原对照",**paired(diff)))
    DEST.mkdir(parents=True,exist_ok=True)
    save(DEST/"独立展示复核.csv",totals)
    save(DEST/"独立展示配对.csv",contrasts)


if __name__=="__main__":
    p=argparse.ArgumentParser(description=__doc__)
    p.add_argument("--analyze",type=int,nargs="+")
    for k in ("series","start","count"):
        p.add_argument("--"+k,type=int)
    p.add_argument("--workers",type=int,default=1)
    args=p.parse_args()
    if args.analyze:
        analyze(args.analyze)
    elif None not in (args.series,args.start,args.count):
        run(args.series,args.start,args.count,args.workers)
    else:
        p.error("请给出运行参数或待核对的批次号")
