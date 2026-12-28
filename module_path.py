"""额外断链复核。只干预亲代曾接收的一个方法通道，子代自己的同代邻居保持不变。"""
import argparse
from collections import Counter

from audit import require
import modules as m
from module_results import delta
import module_transfer as mt
from paired_results import DEST, behavior, joint, save, verified
import protocol as pr


def aliases(traces):
    """诊断别名、类别位、展示顺序是否影响原先已经改变的响应。"""
    counts=Counter()
    for g in range(1,8):
        for lane in range(4):
            rows={a:traces[g,lane,a][0] for a in (0,3,7,8,9,10)}
            for name,project in (("请求",lambda r:behavior(r,24)),
                                 ("调用",lambda r:[x[16:] for x in r[24:48]])):
                data={a:project(r) for a,r in rows.items()}
                base,full=data[0],data[3]
                changed=base!=full
                same=changed and data[9]==full
                order=data[7]!=full or data[8]!=full
                counts.update({name+"改变":int(changed), name+"换名仍相同":int(same),
                               name+"换名仍相同且乱序后变化":int(same and order),
                               name+"换名仍相同且隐藏类别后变化":int(same and data[10]!=full),
                               name+"换名后才变化":int(not changed and data[9]!=base)})
    return counts


def recover(seed,entries):
    traces, it = {}, iter(entries)
    def evaluate(g,i,arm,lesson):
        *head,rows=next(it)
        require(head==[g,i,arm], "断链组别错序")
        m.audit(seed,g,i,m.FREE,rows)
        traces[g,i,arm]=rows,lesson
        return rows
    mt.walk(seed,evaluate)
    require(next(it,None) is None,"多余分支")
    return traces


def sever(images, seed, traces, alternative):
    require(alternative in (2,6),"应当且只应当拿掉一路")
    totals = Counter(子代位置=0, 亲代输入变化=0, 传给子代的展示变化=0, 复跑对数=0,
                     复跑周期=0, 子代调用变化=0, 子代请求变化=0, 子代再展示变化=0,
                     子代原址有效差=0, 子代换址有效差=0, 子代寿命差=0)
    for g in range(2,8):
        for i in range(4):
            parent,source=traces[g-1,i,3]
            other,control=traces[g-1,i,alternative]
            actual,lesson=traces[g,i,3]
            require(not any(source.content+control.content+lesson.content), "方法检测混入具体行为")
            require((source.across==control.across and not any(control.up)) if alternative==2 else
                    (source.up==control.up and not any(control.across)), "切断范围错误")
            require(lesson.up==mt.offer(parent,24),"亲代来源不符")
            totals["子代位置"]+=1
            totals["亲代输入变化"]+=int(source!=control)
            fresh=m.Lesson(up=mt.offer(other,24),across=lesson.across)
            if fresh==lesson:
                continue
            require(source!=control, "相同输入得到不同展示")
            totals["传给子代的展示变化"]+=1
            branch=pr.pair(m.trial,images,11,seed,g,i,m.FREE,fresh)
            require(branch[:12]==actual[:12], "断链改变了此前历史")
            changed=delta(actual,branch)
            def score(r):
                ok=m.audit(seed,g,i,m.FREE,r)[-1]
                return sum(ok[24:36]),sum(ok[36:48])
            a,b=score(actual),score(branch)
            totals.update(dict(复跑对数=1,复跑周期=len(branch),子代调用变化=changed["调用变化"],
                           子代请求变化=changed["独立请求变化"],
                           子代再展示变化=int(mt.offer(actual,24)!=mt.offer(branch,24)),
                           子代原址有效差=a[0]-b[0],子代换址有效差=a[1]-b[1],
                           子代寿命差=len(actual)-len(branch)))
    return totals


def run(series):
    images=m.images()
    seen, batches=set(),[]
    for n in series:
        groups=[]
        for seed,entries in verified(mt.TAG,n,mt.SIZE,images,seen):
            traces=recover(seed,entries)
            groups.append((aliases(traces),sever(images,seed,traces,2),sever(images,seed,traces,6)))
            if len(groups)%64==0:
                print("已核对断链群落",n,len(groups),flush=True)
        batches.append((n,groups))
    batches.append(("合并",[x for _,cases in batches for x in cases]))
    stats,paths=[],[]
    for n,cases in batches:
        stats.append(dict(批次=n,群落=len(cases),**joint(c[0] for c in cases)))
        for i,channel in enumerate(("祖代纵向展示","同代邻系展示"),1):
            paths.append(dict(批次=n,亲代被撤通道=channel,群落=len(cases),
                              **joint(c[i] for c in cases)))
    DEST.mkdir(parents=True,exist_ok=True)
    save(DEST/"换名与乱序.csv",stats)
    save(DEST/"跨两次传递.csv",paths)
    print(stats[-1],paths[-2:],flush=True)


if __name__=="__main__":
    p=argparse.ArgumentParser(description=__doc__)
    p.add_argument("series",nargs="+",type=int)
    run(p.parse_args().series)
