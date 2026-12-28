"""核对原谱系与新入口的全开轨迹。按同一父代以及各自连续换代分开配对。"""
import argparse
from collections import Counter, defaultdict
from itertools import zip_longest

from audit import require
import exchange as ex
import reception as rc
from paired_results import adjustments, behavior, facts, joint, tables, verified, write_tables

NAMES = dict(enumerate(rc.NAMES))
PAIRS = ((1,0), (3,2), (2,0), (3,1), (3,0))
METRICS = ("原址有效", "换址有效", "存活", "接收期补给", "原址等待", "换址等待")


def rebuild(seed, entries, old=None):
    expected = None
    if old is not None:
        expected = {(g,l):r for a,g,l,f,r in old if a==4 and not f}
        require(len(expected)==32, "缺少原对照")
    it = iter(entries)
    samples = {}
    def evaluate(gen, lane, a, lesson, fork):
        *head, rows = next(it)
        require(head==[gen,lane,a,int(fork)], "接收分组错误")
        tape = lesson.tape()
        valid = rc.audit(seed, gen, lane, a, tape, rows)[-1]
        if a==3 and expected is not None:
            require(rows==expected[gen,lane], "上轮全开基线不一致")
        stats = facts(rows, valid, 12)
        stats.update(dict(有示范=int(any(tape)), 读口请求=sum(r[12] for r in rows[:12]),
                          代做次数=sum(r[13]==2 for r in rows[:12]),
                          演示非空时读口=int(any(r[12] and any(tape[4*t:4*t+4])
                                                for t, r in enumerate(rows[:12])))))
        samples[gen,lane,a,fork] = stats, behavior(rows,12), tape
        return rows
    rc.walk(seed, evaluate)
    require(next(it,None) is None, "接收分组过多")
    output, changes = defaultdict(Counter), defaultdict(Counter)
    for gen in range(1,8):
        for lane in range(4):
            for fixed in (False,True):
                data = [samples[gen,lane,a,fixed and a!=3] for a in NAMES]
                if fixed:
                    require(len({tape for _,_,tape in data})==1, "父代片段不同")
                for a,(stats,_,_) in enumerate(data):
                    output[fixed,gen,a].update(stats)
                    output[fixed,0,a].update(stats)
                for a,b in PAIRS:
                    x,y = data[a], data[b]
                    changes[fixed,a,b].update(dict(个体=1, 示范相同=int(x[2]==y[2]),
                        独立请求不同=int(x[1]!=y[1]), 原址请求不同=int(x[1][:12]!=y[1][:12]),
                        换址请求不同=int(x[1][12:]!=y[1][12:])))
    return output, changes


def analyze(series, previous):
    require(not previous or len(series)==len(previous), "前后批次不匹配")
    seen, seen_old = set(), set()
    images = rc.images()
    old_images = ex.images() if previous else None
    batches = []
    for i,n in enumerate(series):
        source = verified(rc.TAG,n,rc.SIZE,images,seen)
        cases = []
        if previous:
            old = verified(ex.TAG,previous[i],ex.SIZE,old_images,seen_old)
            for a,b in zip_longest(source,old):
                require(a and b and a[0]==b[0], "两种实验种子不对应")
                cases.append(rebuild(*a, old=b[1]))
        else:
            cases = [rebuild(*pair) for pair in source]
        batches.append((n,cases))
    if previous:
        print("与原始全开轨迹逐项相同",len(seen)*32)
    batches.append(("合并", [x for _,cases in batches for x in cases]))
    totals, pairs, changes = [], [], []
    for n, group in batches:
        for fixed in (False,True):
            base = dict(批次=n, 来源="同一父代" if fixed else "各自换代")
            for gen in range(8):
                data = [{a:r[fixed,gen,a] for a in NAMES} for r,_ in group]
                tables(data, dict(**base, 世代=str(gen+1) if gen else "后七代"), NAMES,
                       PAIRS, METRICS, totals, pairs)
            for a,b in PAIRS:
                changes.append(dict(**base, 条件=NAMES[a], 对照=NAMES[b],
                                    **joint(r[fixed,a,b] for _,r in group)))
    adjustments([r for r in pairs if r["批次"]=="合并" and r["世代"]=="后七代"
                 and r["指标"]=="换址有效"])
    write_tables("读取", totals, pairs, changes)


if __name__=="__main__":
    p = argparse.ArgumentParser(description=__doc__)
    p.add_argument("series", type=int, nargs="+")
    p.add_argument("--previous", type=int, nargs="+")
    a = p.parse_args()
    analyze(a.series, a.previous)
