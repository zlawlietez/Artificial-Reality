"""只重核群体公开轨迹，不启动分区，不读取密封存储。"""
import argparse
from collections import defaultdict
import csv
from hashlib import sha256
import json
from math import sqrt
from statistics import mean, stdev

from audit import require
from collective import audit_rows, NAMES, paired, ROOT


def metrics(rows):
    cost = sum(r[0] for r in rows)
    return {
        "寿命": len(rows),
        "总指令": cost,
        "每千指令补给": 1000*(len(rows)-48)/cost,
        "获准": sum(r[1] == 2 for r in rows),
        "被拒": sum(r[1] == 1 for r in rows),
        "无请求": sum(not r[1] for r in rows),
        "实际改写": sum(r[3] != r[4] for r in rows),
        "有低票项": sum(r[9] for r in rows),
        "选中低票": sum(r[10] for r in rows),
        "首48周期有低票项": sum(r[9] for r in rows[:48]),
        "首48周期选中低票": sum(r[10] for r in rows[:48]),
        "首48周期获补给次数": sum(r[5] > 0 for r in rows[:48]),
        "首48周期补给量": sum(r[5] for r in rows[:48]),
        "反转后16周期补给量": sum(r[5] for r in rows[32:48]),
    }


def contrast(x):
    avg = mean(x)
    half = 1.96*stdev(x)/sqrt(len(x)) if len(x)>1 else None
    return dict(均差=avg, 下界=avg-half if half is not None else "",
                上界=avg+half if half is not None else "",
                增=sum(v > 0 for v in x), 平=x.count(0), 减=sum(v < 0 for v in x))


def first_switch(vote, explore):
    """仅比较分歧前公开前缀相同的第一次改选。被拒写入没有可观察的值。"""
    t = next((i for i, row in enumerate(explore) if row[10]), None)
    changed = int([r[1:5] for r in vote] != [r[1:5] for r in explore])
    detail = dict(首次改选周期="", 公开写请求序列有别=changed, 首次表决补给="",
                  首次探索补给="", 同获准时表决写零="", 同获准时探索写零="")
    if t is not None:
        require(t < len(vote) and explore[:t] == vote[:t], "首次改选前历史不一致")
        a, b = vote[t], explore[t]
        detail.update(首次改选周期=t+1, 首次表决补给=a[5], 首次探索补给=b[5])
        if a[1] == b[1] == 2:
            detail.update(同获准时表决写零=int(a[4] == 0), 同获准时探索写零=int(b[4] == 0))
    return detail


def read(folder):
    info = json.loads((folder/"核对记录.json").read_text(encoding="utf8"))
    first, count = info["起始种子"], info["种子数"]
    require(0 < count <= 10000 and 0 <= first <= 2**32-count, "重复批次范围错误")
    digest = sha256()
    records = defaultdict(list)
    switches = []
    total = 0
    with (folder/"外部事件.jsonl").open("rb") as f:
        for s in range(first, first+count):
            for n in (3, 100):
                line = f.readline(24000)
                require(line.endswith(b"\n"), "公开记录截断")
                digest.update(line)
                seed, size, arms = json.loads(line)
                require((seed, size) == (s, n) and len(arms) == 3, "缺失或重复配对")
                for arm, rows in enumerate(arms):
                    audit_rows(s, n, arm, rows)
                    total += len(rows)
                    records[n, arm].append({"种子":s, "成员数":n, "规则":NAMES[arm], **metrics(rows)})
                paired(arms)
                switches.append({"种子":s, "成员数":n, **first_switch(arms[1], arms[2])})
        require(not f.read(1) and digest.hexdigest() == info["事件摘要"], "公开记录摘要不符")
    require(info["每侧轨迹"] == count*6 and total == info["每侧周期"], "汇总计数不符")
    return info, records, switches


def save(path, rows):
    with path.open("w", encoding="utf-8-sig", newline="") as f:
        w = csv.DictWriter(f, list(rows[0]))
        w.writeheader()
        w.writerows(rows)


def analyze(folder):
    info, records, switches = read(folder)
    print(info)
    summary, contrasts = [], []
    for size in (3, 100):
        sub = [r for r in switches if r["成员数"] == size and r["首次改选周期"] != ""]
        ok = [r for r in sub if r["同获准时表决写零"] != ""]
        print(size, "首次改选", len(sub), "公开写请求序列有别", sum(r["公开写请求序列有别"] for r in sub),
              "两侧同获准", len(ok), "最高票／低票写零",
              sum(r["同获准时表决写零"] for r in ok), sum(r["同获准时探索写零"] for r in ok))
        for arm, name in enumerate(NAMES):
            block = records[size, arm]
            avg = {key:mean(r[key] for r in block) for key in list(block[0])[3:]}
            row = dict(成员数=size, 规则=name, 平均寿命=avg["寿命"], 平均指令=avg["总指令"],
                       平均每千指令补给=avg["每千指令补给"], 全部周期=sum(r["寿命"] for r in block),
                       有低票项=sum(r["有低票项"] for r in block), 选择低票=sum(r["选中低票"] for r in block),
                       选择过低票的种子数=sum(r["选中低票"]>0 for r in block),
                       首48周期平均补给=avg["首48周期补给量"])
            summary.append(row)
            print(row)
        for a, b in ((1, 0), (2, 1), (2, 0)):
            for metric in ("寿命", "首48周期补给量", "反转后16周期补给量", "每千指令补给"):
                diff = [x[metric]-y[metric] for x,y in zip(records[size,a], records[size,b])]
                row = dict(成员数=size, 条件=NAMES[a], 对照=NAMES[b], 指标=metric, **contrast(diff))
                if metric == "寿命":
                    print(row)
                contrasts.append(row)
    save(folder/"首次改选.csv", switches)
    save(folder/"逐种子指标.csv", [r for block in records.values() for r in block])
    save(folder/"汇总.csv", summary)
    save(folder/"配对差值.csv", contrasts)
    return summary, contrasts


if __name__ == "__main__":
    parser = argparse.ArgumentParser(description=__doc__)
    parser.add_argument("--series", required=True, type=int)
    args = parser.parse_args()
    analyze(ROOT/"runs"/f"群体-{args.series}")
