"""只使用外部日志复核分支、错配、反转和按种子配对的差异。"""
import argparse
from collections import defaultdict
from math import sqrt
from pathlib import Path
from statistics import mean, stdev

from public import ARMS, GROUPS, check, records


def collect(path):
    runs = defaultdict(list)
    previous = {}
    series = None
    for _, p in records(path):
        _, batch, s, g, a, donor, shift, rule, fresh, before, rows, after = p
        series = series or batch
        check(batch == series and before[0] == previous.get((s, g, a), [0])[0])
        key = s, g, a
        if key in previous:
            check(previous[key][:5] == before[:5])
            if before[0] != 16 or a == 1:
                check(previous[key][5] == before[5])
        check(shift == (3 if before[0] >= 16 and a != 1 else 0))
        check(rule == (2 if before[0] >= 32 and a not in (1, 2) else 1))
        check(fresh == (not before[0] or a == 3 and before[0] in (16, 32)))
        check(donor == s or a in (4, 5))
        runs[key].extend(rows)
        previous[key] = after
    seeds = sorted({s for s, _, _ in runs})
    check(len(seeds) >= 2 and len(runs) == len(seeds)*len(GROUPS)*len(ARMS))
    check(all(not any(p[1]) for p in previous.values()))
    for g in range(3):
        for j, s in enumerate(seeds):
            main = runs[s, g, 0]
            for a, end in [(1, 16), (2, 32), (3, 16)]:
                check([r for r in main if r[0] < end] ==
                      [r for r in runs[s, g, a] if r[0] < end])
            donor = runs[seeds[(j+1) % len(seeds)], g, 0]
            pulses = {(r[0], r[1]): r[11] for r in donor}
            check(all(pulses.get((r[0], r[1]), 0) == r[11] for r in runs[s, g, 4]))
            check([r[:2]+r[3:12] for r in donor] ==
                  [r[:2]+r[3:12] for r in runs[s, g, 5]])
            check(all(not r[11] for r in runs[s, g, 6]))
    return seeds, runs


def interval(values):
    delta = 1.96 * stdev(values) / sqrt(len(values))
    m = mean(values)
    return f"{m:+.3f}〔{m-delta:+.3f}，{m+delta:+.3f}〕"


def rates(rows, start, end):
    sample = [r for r in rows if start <= r[0] < end]
    return 100 * sum(bool(r[8]) for r in sample) / len(sample)


def report(path):
    seeds, runs = collect(path)
    print("种子", len(seeds), "轨迹", len(runs), "含共同前缀的时间片", sum(map(len, runs.values())))
    print("按种子配对。周期差以每个初始槽位计，补给率差以百分点计。")
    for g, name in enumerate(GROUPS):
        n = 3 if g else 1
        print(name)
        for a, arm in enumerate(ARMS):
            life = [len(runs[s, g, a])/n for s in seeds]
            print(arm, f"{mean(life):.3f}", end="　")
        print()
        for a in (1, 2, 3, 4, 6):
            diffs = [(len(runs[s, g, 0])-len(runs[s, g, a]))/n for s in seeds]
            print("延续迁移减"+ARMS[a], interval(diffs), "增平减", sum(d > 0 for d in diffs),
                  diffs.count(0), sum(d < 0 for d in diffs))
        for a in (0, 2, 3, 4, 6):
            scores = [[rates(runs[s, g, a], lo, hi) for s in seeds]
                      for lo, hi in [(0, 16), (16, 32), (32, 40), (40, 48)]]
            print(ARMS[a], "四段补给率", *(round(mean(v), 3) for v in scores))
        def change(seed, arm):
            rows = runs[seed, g, arm]
            return rates(rows, 40, 48) - rates(rows, 32, 40)
        print("反转与未反转的前后差之差", interval([change(s, 0)-change(s, 2) for s in seeds]))


if __name__ == "__main__":
    parser = argparse.ArgumentParser(description=__doc__)
    parser.add_argument("--series", type=int, default=1)
    a = parser.parse_args()
    report(Path(__file__).resolve().parent / "runs" / str(a.series) / "外部事件.jsonl")
