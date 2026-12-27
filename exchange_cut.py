"""从混合纵向组逐个拿掉未获奖片段。保持其余帧在原位，分支不进入下一代。"""
import argparse
from collections import Counter
from hashlib import sha256
import json

from audit import require
from collective_results import contrast, save
import exchange as ex
from exchange_results import DEST, requests, sum_counters
from isolate import ROOT
import lineage as ln
import protocol as pr


def mask(lesson):
    frames = bytearray(lesson.tape())
    for j, k in enumerate(ex.PLANS[lesson.plan]):
        if k < len(lesson.slots) and not lesson.slots[k].paid:
            frames[j*12:j*12+12] = bytes(12)
    return bytes(frames)


def endpoints(rows, valid):
    return dict(演示补给=sum(r[8] for r in rows[:12]), 独立有效=sum(valid[12:24]),
                换址有效=sum(valid[24:36]), 寿命=len(rows))


def independent_matches(lesson, rows):
    """遮去示范后仍按原接收槽查找。另保留时点、地址、新值和实得补给用于精确配对。"""
    return {(i, r[0], r[4], r[6], r[8])
            for i, clip in enumerate(lesson.slots) if not clip.paid
            for r in rows[12:24] if r[8] and
            any(ex.matches(clip.data[k:k+4], r) for k in (0, 4, 8))}


def ancestors(history, lesson, gen, lane, rows, counts):
    """仅适用于无横向输入的纵向谱系。按连续传递的原片段追踪，重生的同内容另计。"""
    for clip, (_, success) in zip(lesson.slots, ex.review(lesson, rows)):
        key = clip.born, clip.lane, clip.data
        age = gen-clip.born
        require(clip.lane==lane and age>=1, "纵向来源不符")
        seen = clip.paid
        if age>1:
            last, prior = history[key]
            require(last==gen-1, "片段来源中断")
            seen = seen or prior
            if not seen:
                counts["跨至少两代从未获奖"] += 1
                counts["跨至少两代首次获奖"] += int(success)
                counts["跨至少三代首次获奖"] += int(success and age>=3)
        history[key] = gen, seen or success


def compare(img, seed, entries):
    require(len(entries) == ex.SIZE, "群落记录不完整")
    it = iter(entries)
    result, history = [], {}
    for gen in range(1, 8):
        result.append(Counter(dict(个体数=4, 有未奖片段=0, 复跑对数=0, 复跑周期=0, 独立请求变化=0,
                                   演示补给=0, 独立有效=0, 换址有效=0, 寿命=0,
                                   换址增=0, 换址减=0, 独立增=0, 独立减=0,
                                   独立原样获奖=0, 遮去仍然获奖=0, 仅遮去后获奖=0, 同时同动作同补给=0,
                                   跨至少两代从未获奖=0, 跨至少两代首次获奖=0, 跨至少三代首次获奖=0)))

    def evaluate(arm, gen, lane, lesson, fork):
        *head, rows = next(it)
        require(head == [arm, gen, lane, int(fork)], "分组不符")
        if arm!=4 or fork:
            return rows
        tape = lesson.tape()
        alt = mask(lesson)
        rev = ex.regime(seed, gen)
        def score(data, r):
            valid = ln.audit(seed*4+lane, gen, data, r, exchange=True, reverse=rev)[-1]
            return endpoints(r, valid)
        actual = score(tape, rows)
        if gen:
            ancestors(history, lesson, gen, lane, rows, result[gen-1])
        if alt == tape:
            return rows
        require(gen>0 and any(not c.paid for c in lesson.slots), "不应出现差异")
        changed = pr.pair(ex.trial, img, 2, seed, gen, lane, alt)
        other = score(alt, changed)
        counts = result[gen-1]
        left, right = independent_matches(lesson, rows), independent_matches(lesson, changed)
        a, b = {x[0] for x in left}, {x[0] for x in right}
        counts.update(dict(独立原样获奖=len(a), 遮去仍然获奖=len(a & b), 仅遮去后获奖=len(b-a),
                           同时同动作同补给=len({x[0] for x in left & right})))
        counts.update(dict(有未奖片段=1, 复跑对数=1, 复跑周期=len(changed),
                           独立请求变化=int(requests(rows)!=requests(changed))))
        for key in actual:
            counts[key] += actual[key]-other[key]
        for window in ("独立", "换址"):
            a, b = actual[window+"有效"], other[window+"有效"]
            counts[window+"增"] += int(a>b)
            counts[window+"减"] += int(a<b)
        return rows

    ex.walk(seed, evaluate)
    return result


def run(root, batches, dest):
    img = ex.images()
    splits, keys = [], set()
    for n in batches:
        folder = root/f"{ex.TAG}-{n}"
        info = json.loads((folder/"核对记录.json").read_text(encoding="utf8"))
        require([sha256(v).hexdigest() for v in img]==info["映像摘要"], "分支映像不符")
        cases = []
        for seed, entries in pr.read(folder, ex.SIZE):
            require(seed not in keys, "重复种子")
            keys.add(seed)
            cases.append((seed, compare(img, seed, entries)))
            if len(cases)%24==0:
                print("已核对未奖片段", n, len(cases), flush=True)
        splits.append((n, cases))
    splits.append(("合并", [pair for _, group in splits for pair in group]))
    counts, comparisons = [], []
    for batch, group in splits:
        for env in ("全部", *ex.CLIMATES):
            matched = [rows for seed, rows in group if env=="全部" or ex.CLIMATES[seed%3]==env]
            if not matched:
                continue
            for t in range(8):
                data = [row[t] if t<7 else sum_counters(row) for row in matched]
                meta = dict(批次=batch, 环境=env, 世代=str(t+2) if t<7 else "后七代", 群落数=len(data))
                counts.append(dict(**meta, **sum_counters(data)))
                for key in ("演示补给", "独立有效", "换址有效", "寿命"):
                    comparisons.append(dict(**meta, 指标=key,
                                            **contrast([r[key]/r["个体数"] for r in data])))
    dest.mkdir(parents=True, exist_ok=True)
    save(dest/"未获奖片段消融.csv", counts)
    save(dest/"消融配对.csv", comparisons)
    print(next(r for r in counts if r["批次"]=="合并" and r["环境"]=="全部" and r["世代"]=="后七代"))


if __name__=="__main__":
    p = argparse.ArgumentParser(description=__doc__)
    p.add_argument("series", nargs="+", type=int)
    run(ROOT/"runs", p.parse_args().series, DEST)
