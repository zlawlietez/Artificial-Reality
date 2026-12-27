"""由外部账目重建全部代际输入及末代分支。以四条谱系组成的群落为配对单位。"""
import argparse
from collections import Counter, defaultdict
from fractions import Fraction
import json
from statistics import mean

from audit import require
from collective_results import contrast, save
import exchange as ex
from isolate import ROOT
import lineage as ln
import protocol as pr

DEST = ROOT/"runs"/"双向汇总"
PAIRS = ((1, 0), (2, 0), (3, 0), (4, 0), (4, 1), (4, 2), (4, 3),
         (5, 4), (6, 4), (7, 4), (7, 5), (7, 6))
METRICS = ("演示补给", "独立有效", "换址有效", "独立首效等待", "换址首效等待", "寿命",
           "覆盖位置", "独有位置", "片段数", "后四代减前三代换址有效")


def attempts(lesson, slot, rows):
    clip = lesson.slots[slot]
    for t, r in enumerate(rows[:12]):
        if ex.PLANS[lesson.plan][t//3] == slot and ex.matches(clip.data[4*(t%3):], r):
            yield t%3, r


def measures(seed, gen, lane, lesson, rows, valid, origins):
    first, moved = valid[12:24], valid[24:36]
    def delay(values):
        return next((j+1 for j, ok in enumerate(values) if ok), 13)
    result = Counter(dict(个体数=1, 片段数=len(lesson.slots), 直接复制=sum(r[13]==2 for r in rows),
                          实传字节=len(lesson.slots)*24, 演示补给=sum(r[8] for r in rows[:12]),
                          独立有效=sum(first), 换址有效=sum(moved),
                          独立首效等待=delay(first), 换址首效等待=delay(moved), 寿命=len(rows),
                          有效但池空=sum(ok and not r[8] and not r[10] for ok, r in zip(valid, rows)),
                          已改未达标=sum(not ok and r[3]>=2 and r[5]!=r[6] for ok, r in zip(valid, rows)),
                          旧片段=0, 他系来源=0, 未获奖片段=0, 未奖后重做=0, 未奖后得奖=0,
                          未奖后仅复制得奖=0, 换规则未奖后得奖=0, 原先未达标现得奖=0,
                          未奖独立重现得奖=0, 获奖再得奖=0, 获奖未重做=0, 获奖重做未得奖=0,
                          新片段未奖转得奖=0, 新片段改规则未奖转得奖=0, 新片段改规则原未达标转得奖=0))
    for slot, clip in enumerate(lesson.slots):
        result["旧片段"] += int(gen-clip.born>1)
        result["他系来源"] += int(lane!=clip.lane)
        tried = list(attempts(lesson, slot, rows))
        successes = [(i, r) for i, r in tried if r[8]]
        if clip.paid:
            result["获奖再得奖"] += int(bool(successes))
            result["获奖未重做"] += int(not tried)
            result["获奖重做未得奖"] += int(bool(tried) and not successes)
            continue
        result["未获奖片段"] += 1
        result["未奖后重做"] += int(bool(tried))
        result["未奖后得奖"] += int(bool(successes))
        result["未奖后仅复制得奖"] += int(bool(successes) and all(r[13]==2 for _, r in successes))
        result["换规则未奖后得奖"] += int(bool(successes) and
                                         ex.regime(seed, gen) != ex.regime(seed, gen-1))
        # 首次写入这个片段的公开账目，排除未执行和资源耗尽。重复片段按最早对应窗口核对。
        source = origins[clip.born, clip.lane, clip.data]
        missed = any(source[i][3]>=2 and source[i][5]!=source[i][6] and not source[i][8]
                     and source[i][10]>0 for i, _ in successes)
        result["原先未达标现得奖"] += int(missed)
        if gen-clip.born==1 and successes:
            result["新片段未奖转得奖"] += 1
            if ex.regime(seed, gen) != ex.regime(seed, gen-1):
                result["新片段改规则未奖转得奖"] += 1
                result["新片段改规则原未达标转得奖"] += int(missed)
        result["未奖独立重现得奖"] += int(any(r[8] and ex.matches(clip.data[k:k+4], r)
                                              for r in rows[12:24] for k in (0, 4, 8)))
    return result


def requests(rows):
    return [(min(r[3], 2), r[4], r[6]) for r in rows[12:36]]


def rebuild(seed, entries, donors=None):
    require(len(entries)==ex.SIZE, "群落缺少条件")
    groups, origins = defaultdict(Counter), defaultdict(dict)
    coverage, references = defaultdict(Counter), {}
    it = iter(entries)
    reference_scores, prior_efficiency = {}, {}

    def evaluate(arm, gen, lane, lesson, fork):
        *head, rows = next(it)
        require(head==[arm, gen, lane, int(fork)], "条件错序")
        tape = lesson.tape()
        source = origins[4 if fork else arm]
        valid = ln.audit(seed*4+lane, gen, tape, rows, exchange=True, reverse=ex.regime(seed, gen))[-1]
        stats = measures(seed, gen, lane, lesson, rows, valid, source)
        if gen==6 and arm==0:
            reference_scores[lane] = stats["换址有效"]
        if gen==6 and arm==4 and stats["实传字节"]:
            prior_efficiency[lane] = Fraction(stats["换址有效"]-reference_scores[lane],
                                              stats["实传字节"])
        if donors is not None and gen==7 and (arm==4 or fork and arm!=2):
            other = (lane-1)%4
            category = "任一方空白"
            if lane in prior_efficiency and other in prior_efficiency:
                diff = prior_efficiency[other]-prior_efficiency[lane]
                category = "对方较高" if diff>0 else "对方较低" if diff<0 else "相同"
            donors[category, arm].update({k:stats[k] for k in
                                          ("个体数", "实传字节", "演示补给", "独立有效", "换址有效")})
        k = (arm, gen, fork)
        coverage[k].update({r[4] for r, v in zip(rows[24:36], valid[24:36]) if v})
        stats["片段变化"] = stats["顺序变化"] = stats["画面变化"] = stats["独立请求变化"] = 0
        if arm==4:
            references[gen, lane] = lesson, rows
        if fork or arm in (5, 6, 7):
            baseline, previous = references[gen, lane]
            stats["片段变化"] = int(lesson.slots != baseline.slots)
            stats["顺序变化"] = int(lesson.plan != baseline.plan)
            stats["画面变化"] = int(tape != baseline.tape())
            stats["独立请求变化"] = int(requests(rows) != requests(previous))
            if tape==baseline.tape():
                require(rows==previous, "同初始条件和输入却给出不同轨迹")
            if fork:
                require(len(baseline.slots)==len(lesson.slots), "末代分支容量不符")
                if arm==5:
                    require(lesson.slots==baseline.slots, "方式分支混入外来内容")
                if arm in (2, 6):
                    require(lesson.plan==baseline.plan, "内容分支改变排法")
                if arm in (6, 7):
                    require([c.paid for c in lesson.slots]==[c.paid for c in baseline.slots],
                            "横向交换改变奖赏类别")
        groups[k].update(stats)
        if not fork:
            for j, clip in enumerate(ex.fresh(rows, gen, lane)):
                source.setdefault((gen, lane, clip.data), rows[12+3*j:15+3*j])
        return rows

    ex.walk(seed, evaluate)
    for k, stats in groups.items():
        require(stats["个体数"]==ex.LANES, "谱系数不符")
        stats["覆盖位置"] = len(coverage[k])
        stats["独有位置"] = sum(n==1 for n in coverage[k].values())
    return groups


def combine(group, arm, label):
    if label=="同父末代":
        return group[arm, 7, arm!=4]
    if label=="后七代":
        rows = [group[arm, g, False] for g in range(1, 8)]
        value = sum_counters(rows)
        value["后四代减前三代换址有效"] = (mean(r["换址有效"] for r in rows[3:])-
                                         mean(r["换址有效"] for r in rows[:3]))/4
        return value
    return group[arm, int(label)-1, False]


def sum_counters(rows):
    out = Counter()
    for row in rows:
        out.update(row)
    return out


def normalized(row, key):
    if key=="后四代减前三代换址有效":
        return row[key]
    if key in ("覆盖位置", "独有位置"):
        return row[key]*4/row["个体数"]
    return row[key]/row["个体数"]


def summarize(batch, climate, communities):
    summary, contrasts = [], []
    base = dict(批次=batch, 环境=climate, 群落数=len(communities))
    for label in [str(i) for i in range(1, 9)]+["后七代", "同父末代"]:
        arms = (4, *ex.FORKS) if label=="同父末代" else range(8)
        rows = {a:[combine(c, a, label) for c in communities] for a in arms}
        for a, data in rows.items():
            s = sum_counters(data)
            s.pop("后四代减前三代换址有效", None)
            summary.append(dict(**base, 世代=label, 条件=ex.NAMES[a], **s))
        pairs = [(a, 4) for a in ex.FORKS] if label=="同父末代" else PAIRS
        for a, b in pairs:
            for key in METRICS:
                if key not in rows[a][0]:
                    continue
                delta = [normalized(x, key)-normalized(y, key) for x, y in zip(rows[a], rows[b])]
                contrasts.append(dict(**base, 世代=label, 条件=ex.NAMES[a], 对照=ex.NAMES[b],
                                      指标=key, **contrast(delta)))
    return summary, contrasts


def analyze(root, series, dest):
    seen, samples, summaries, contrasts = set(), [], [], []
    by_donor = defaultdict(Counter)
    versions = None
    for n in series:
        folder = root/f"{ex.TAG}-{n}"
        info = json.loads((folder/"核对记录.json").read_text(encoding="utf8"))
        require(versions is None or versions==info["映像摘要"], "映像不一致")
        versions = info["映像摘要"]
        cases = []
        for seed, entries in pr.read(folder, ex.SIZE):
            require(seed not in seen, "群落种子重叠")
            seen.add(seed)
            cases.append((seed, rebuild(seed, entries, by_donor)))
        print(n, len(cases), info["配对轨迹"], info["配对周期"], info["事件摘要"], flush=True)
        samples.append((n, cases))
    samples.append(("合并", [row for _, cases in samples for row in cases]))
    for batch, cases in samples:
        for env in ("全部", *ex.CLIMATES):
            matched = [c for s, c in cases if env=="全部" or ex.CLIMATES[s%3]==env]
            if matched:
                s, d = summarize(batch, env, matched)
                summaries.extend(s)
                contrasts.extend(d)
    dest.mkdir(parents=True, exist_ok=True)
    save(dest/"分代汇总.csv", summaries)
    save(dest/"群落配对.csv", contrasts)
    save(dest/"供体分层.csv", [dict(上代对照=key, 条件=ex.NAMES[a], **vals)
                          for (key, a), vals in sorted(by_donor.items())])


if __name__ == "__main__":
    p = argparse.ArgumentParser(description=__doc__)
    p.add_argument("series", nargs="+", type=int)
    analyze(ROOT/"runs", p.parse_args().series, DEST)
