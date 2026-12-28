"""匿名模块的外部核算。按一个独立个体或四谱系群落配对，逐项重建公开输入。"""
import argparse
from collections import Counter, defaultdict

from audit import require
import exchange as ex
import modules as m
import module_transfer as mt
from module_view import Archive
from paired_results import (DEST, adjustments, behavior, facts, joint, paired, save,
                            tables, verified, write_tables)

LOCAL = ((2,0),(2,1),(2,3),(2,7),(2,8),(2,9),(4,2),(4,5),(4,6),(10,2),(10,11),(10,12))
SOCIAL = ((1,0),(2,0),(3,0),(4,0),(5,4),(5,3),(6,0),(3,6),(3,2),(3,7),(3,8),
          (3,9),(3,10),(5,11))
METRICS = ("换址有效","原址有效","存活","独立调用","换址调用","原址等待","换址等待","接收期补给")
PERIODS = ("交流前","接收期","独立","换址")


def calls(rows, start):
    return [v for r in rows[start:start+12] for v in r[16:] if v]


def measures(seed, gen, lane, kind, rows, lesson, archive=None, arm=None):
    ok = m.audit(seed,gen,lane,kind,rows)[-1]
    if archive is not None:
        archive.add(gen,lane,kind if arm is None else arm,rows,ok)
    result = facts(rows,ok,24)
    for i, name in enumerate(PERIODS):
        ids = calls(rows,12*i)
        result[name+"调用"] = len(ids)
        result[name+"调用者"] = int(bool(ids))
        result[name+"涉及模块"] = len(set(ids))
        result[name+"相邻重复"] = sum(a==b for a,b in zip(ids,ids[1:]))
        result[name+"相邻机会"] = max(0,len(ids)-1)
    result.update(dict(发出展示=int(any(r[12] for r in rows[:12]+rows[24:36])),
                       展示帧=sum(bool(r[12]) for r in rows[:12]+rows[24:36]),
                       展示匹配帧=sum(r[12]>16 for r in rows[:12]+rows[24:36]),
                       纵向可见=int(any(lesson.up)), 横向可见=int(any(lesson.across)),
                       内容可见=int(any(lesson.content)),
                       纵向读口=sum(r[13] for r in rows), 横向读口=sum(r[14] for r in rows),
                       内容读口=sum(r[15] for r in rows)))
    return result


def delta(left, right):
    a,b = behavior(left,24), behavior(right,24)
    x,y = left[24:48],right[24:48]
    return Counter(个体=1, 原址请求变化=int(a[:12]!=b[:12]), 换址请求变化=int(a[12:]!=b[12:]),
                   独立请求变化=int(a!=b),
                   调用变化=int([r[16:] for r in x]!=[r[16:] for r in y]),
                   原址首步变化=int(a[0]!=b[0]), 换址首步变化=int(a[12]!=b[12]))


def local(seed, entries, archive=None):
    require([h for *h,_ in entries]==[[k] for k in range(m.SIZE)], "个体条件缺失或错序")
    traces = [r for _,r in entries]
    m.check_local(traces)
    scores = {k:measures(seed,0,m.local_lane(seed),k,r,m.Lesson(),archive) for k,r in enumerate(traces)}
    if archive is not None:
        archive.complete()
    changes = {(a,b):delta(traces[a],traces[b]) for a,b in LOCAL}
    return scores,changes


def structure(seq, left, right):
    # 同一份发送示范为准。只比较最先两次的相同/不同，不要求编号相同。
    # 收到至少两帧才进分母；无足够后续调用按无复现计算。
    sent = [v&15 for v in seq if v]
    eligible = len(sent)>=2
    def response(rows):
        ids=calls(rows,24)
        return int(eligible and len(ids)>=2 and (ids[0]==ids[1])==(sent[0]==sent[1]))
    a,b=response(left),response(right)
    return Counter(有展示=int(bool(sent)), 两帧机会=int(eligible),
                   两帧同名=int(eligible and sent[0]==sent[1]),
                   接收复现=a, 无示范复现=b, 仅接收复现=int(a>b), 仅无示范复现=int(a<b))


def social(seed, entries, archive=None):
    require(len(entries)==mt.SIZE, "群落大小错误")
    it = iter(entries)
    scores, changes, patterns = defaultdict(Counter),defaultdict(Counter),defaultdict(Counter)
    traces = {}
    def evaluate(gen,lane,arm,lesson):
        *head, rows = next(it)
        require(head==[gen,lane,arm], "传递分组错误")
        stats = measures(seed,gen,lane,m.FREE,rows,lesson,archive,arm)
        scores[gen,arm].update(stats)
        if gen:
            scores[8,arm].update(stats)
        traces[gen,lane,arm] = rows,lesson
        return rows
    mt.walk(seed,evaluate)
    require(next(it,None) is None, "多余分支")
    for gen in range(1,8):
        for lane in range(4):
            for a,b in SOCIAL:
                left,source=traces[gen,lane,a]
                right,control=traces[gen,lane,b]
                d=delta(left,right)
                d["输入变化"]=int(source!=control)
                d["纵向输入变化"]=int(source.up!=control.up)
                d["横向输入变化"]=int(source.across!=control.across)
                d["内容变化"]=int(source.content!=control.content)
                changes[a,b].update(d)
            for a in (1,2):
                rows,lesson=traces[gen,lane,a]
                channel=lesson.up if a==1 else lesson.across
                patterns[a].update(structure(channel,rows,traces[gen,lane,0][0]))
    if archive is not None:
        archive.complete()
    return scores,changes,patterns


def tables_for(batches, individual):
    names = dict(enumerate(m.NAMES if individual else mt.NAMES))
    comparisons = LOCAL if individual else SOCIAL
    totals, pairs, changes, relation, slopes = [], [], [], [], []
    for batch,data in batches:
        for gen in ([None] if individual else range(9)):
            if gen is None:
                group = [row[0] for _,row in data]
                stage="个体"
            else:
                group = [{a:row[0][gen,a] for a in names if gen or a in mt.MAIN}
                         for _,row in data]
                stage="后七代" if gen==8 else str(gen+1)
            available = {a:n for a,n in names.items() if a in group[0]}
            tests = [(a,b) for a,b in comparisons if a in available and b in available]
            tables(group,dict(批次=batch,世代=stage),available,tests,METRICS,totals,pairs)
        for a,b in comparisons:
            changes.append(dict(批次=batch,条件=names[a],对照=names[b],
                                **joint(r[1][a,b] for _,r in data)))
        if individual:
            continue
        for a in (1,2):
            items = [r[2][a] for _,r in data]
            change = [(r["接收复现"]-r["无示范复现"])/28 for r in items]
            relation.append(dict(批次=batch,条件=names[a],群落数=len(data),
                                 **joint(items),**paired(change)))
        for a,b in comparisons:
            if a not in mt.MAIN or b not in mt.MAIN:
                continue
            def trend(r):
                x = [r[g,a]["换址有效"]-r[g,b]["换址有效"] for g in range(1,8)]
                return (sum(x[3:])/4-sum(x[:3])/3)/4
            slopes.append(dict(批次=batch,条件=names[a],对照=names[b],群落数=len(data),
                               **paired([trend(r[0]) for _,r in data])))
    adjustments([p for p in pairs if p["批次"]=="合并" and p["指标"]=="换址有效"
                 and p["世代"] in ("个体","后七代")])
    write_tables("个体" if individual else "方法",totals,pairs,changes)
    if not individual:
        save(DEST/"两次调用关系.csv",relation)
        save(DEST/"代际进步.csv",slopes)


def analyze(numbers, individual):
    seen, batches, images = set(), [], m.images()
    archive = Archive(individual)
    mod, process = (m,local) if individual else (mt,social)
    for n in numbers:
        source = verified(mod.TAG,n,mod.SIZE,images,seen)
        batches.append((n,[(seed,process(seed,entries,archive)) for seed,entries in source]))
    batches.append(("合并",[x for _,cases in batches for x in cases]))
    tables_for(batches,individual)
    archive.save(DEST)


if __name__=="__main__":
    parser=argparse.ArgumentParser(description=__doc__)
    parser.add_argument("section",choices=["个体","传递"])
    parser.add_argument("series",nargs="+",type=int)
    a=parser.parse_args()
    analyze(a.series,a.section=="个体")
