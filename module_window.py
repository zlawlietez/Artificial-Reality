"""换址时干预的分段复核。仅从已核验的外部事件分开首周期和其后十一周期。"""
import argparse
from collections import Counter
from math import sqrt
from statistics import stdev
from audit import require
import modules as m
from paired_results import DEST, joint, paired, save, verified
import routing as rt

ARMS=(m.FREE,m.LATE_CHARGE,m.LATE_RAND,m.LATE)
PAIRS=((m.LATE,m.FREE),(m.LATE_RAND,m.FREE),(m.LATE_CHARGE,m.FREE),
       (m.LATE,m.LATE_CHARGE),(m.LATE_RAND,m.LATE_CHARGE),(m.LATE,m.LATE_RAND))
WINDOWS=(("首周期",36,37),("后十一周期",37,48),("完整窗口",36,48))


def outcomes(rows,ok,start,stop):
    part=rows[start:stop]
    r=Counter(合法写入=sum(e[3]>=2 for e in part),
              改变数值=sum(e[5]!=e[6] for e in part),
              有效改写=sum(ok[start:stop]),
              获得补给=sum(e[8] for e in part))
    require(r["有效改写"]<=r["改变数值"]<=r["合法写入"]<=stop-start,"改写计数异常")
    return r


def check(seed,entries,review):
    traces=dict(entries)
    expect=rt.ARMS if review else tuple(range(m.SIZE))
    require(tuple(traces)==expect and len(entries)==len(expect),"换址对照不全")
    (rt.check if review else m.check_local)(traces)
    record={}
    for k in ARMS:
        rows=traces[k]
        ok=m.audit(seed,0,m.local_lane(seed),k,rows)[-1]
        for name,start,stop in WINDOWS:
            record[k,name]=outcomes(rows,ok,start,stop)
        require(record[k,"完整窗口"]==record[k,"首周期"]+record[k,"后十一周期"],"分段加和不符")
    return record


def ratios(cases,a,b):
    """相同个体配对的一阶线性化。每个个体的全部写入共同贡献一次。"""
    n=len(cases)
    left=joint(row[a] for row in cases)
    right=joint(row[b] for row in cases)
    x,y=left["改变数值"],right["改变数值"]
    if not x or not y:
        return dict(有效占比差="",占比差下界="",占比差上界="",次数项="",占比项="")
    p,q=left["有效改写"]/x,right["有效改写"]/y
    def residue(row,k,rate,total):
        return (row[k]["有效改写"]-rate*row[k]["改变数值"])*n/total
    delta=[residue(row,a,p,x)-residue(row,b,q,y) for row in cases]
    half=1.96*stdev(delta)/sqrt(n) if n>1 else None
    # 两组交换位置只改变符号。分解是算术恒等式，不估计两条独立因果路径。
    volume=(x-y)*(p+q)/2
    rate=(p-q)*(x+y)/2
    require(abs(volume+rate-(left["有效改写"]-right["有效改写"]))<1e-7,"占比分解不符")
    return dict(有效占比差=p-q,占比差下界=p-q-half if n>1 else "",
                占比差上界=p-q+half if n>1 else "",次数项=volume,占比项=rate)


def summarize(numbers,review):
    mod=rt if review else m
    title="独立复核" if review else "个体实验"
    seen,images=set(),mod.images()
    batches=[]
    for n in numbers:
        src=verified(mod.TAG,n,mod.SIZE,images,seen)
        batches.append((n,[check(seed,entries,review) for seed,entries in src]))
    batches.append(("合并",[r for _,cases in batches for r in cases]))
    totals,contrasts=[],[]
    for batch,cases in batches:
        for name,_,_ in WINDOWS:
            head=dict(实验=title,批次=batch,窗口=name,配对个体=len(cases))
            for a in ARMS:
                totals.append(dict(**head,条件=m.NAMES[a],**joint(r[a,name] for r in cases)))
            for a,b in PAIRS:
                diff=[r[a,name]["有效改写"]-r[b,name]["有效改写"] for r in cases]
                contrasts.append(dict(**head,条件=m.NAMES[a],对照=m.NAMES[b],
                                      有效改写差=sum(diff),**paired(diff),
                                      **ratios(cases,(a,name),(b,name))))
    return totals,contrasts


if __name__=="__main__":
    p=argparse.ArgumentParser(description=__doc__)
    p.add_argument("--local",nargs="+",type=int,required=True)
    p.add_argument("--review",nargs="+",type=int,required=True)
    args=p.parse_args()
    a,b=summarize(args.local,False)
    c,d=summarize(args.review,True)
    DEST.mkdir(parents=True,exist_ok=True)
    save(DEST/"换址分段.csv",a+c)
    save(DEST/"换址分段配对.csv",b+d)
