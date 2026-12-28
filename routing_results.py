"""独立复核的比较清单在新种子运行前单列。两项结果为总寿命和换址有效改写。"""
import argparse

from audit import require
import modules as m
from module_results import measures, delta
from paired_results import DEST, adjustments, joint, tables, verified, write_tables
from module_view import Archive
import routing as rt

TESTS = ((m.FREE,m.RANDOM),(m.FREE,rt.WRONG),(m.FREE,rt.FIXED),
         (m.FREE,rt.TIES),(rt.TIES,m.RANDOM),(m.RANDOM,rt.FIXED),
         (m.FIRST,m.FIRST_RAND),(m.LATE,m.FREE),(m.LATE,m.LATE_RAND),(m.LATE,m.LATE_CHARGE))
METRICS = ("存活","换址有效","原址有效","独立涉及模块","独立相邻重复")


def check(seed,entries,archive=None):
    require(len(entries)==rt.SIZE,"复核数量不符")
    traces = {k:r for k,r in entries}
    rt.check(traces)
    scores = {}
    for index,(k,rows) in enumerate(traces.items()):
        kind = k if k<m.SIZE else m.FREE
        stats = measures(seed,0,m.local_lane(seed),kind,rows,m.Lesson(),archive,index)
        for name,window in (("一至十二",rows[:12]),("十三至二十四",rows[12:24]),
                            ("二十五至三十六",rows[24:36]),("三十七至四十八",rows[36:48]),
                            ("四十八之后",rows[48:])):
            stats[name+"获补"] = sum(r[8] for r in window)
        scores[k]=stats
    if archive is not None:
        archive.complete()
    changes = {(a,b):delta(traces[a],traces[b]) for a,b in TESTS}
    return scores,changes


def analyze(series):
    batches, seen, images = [],set(),rt.images()
    archive=Archive(True,review=True)
    for n in series:
        source = verified(rt.TAG,n,rt.SIZE,images,seen)
        batches.append((n,[check(seed,entries,archive) for seed,entries in source]))
    batches.append(("合并",[x for _,cases in batches for x in cases]))
    totals, pairs, changes = [],[],[]
    for n,cases in batches:
        tables([r[0] for r in cases],dict(批次=n),rt.NAMES,TESTS,METRICS,totals,pairs)
        for a,b in TESTS:
            changes.append(dict(批次=n,条件=rt.NAMES[a],对照=rt.NAMES[b],
                                **joint(row[1][a,b] for row in cases)))
    adjustments([r for r in pairs if r["批次"]=="合并" and r["指标"] in ("存活","换址有效")])
    write_tables("复核",totals,pairs,changes)
    archive.save(DEST)


if __name__=="__main__":
    p=argparse.ArgumentParser(description=__doc__)
    p.add_argument("series",type=int,nargs="+")
    analyze(p.parse_args().series)
