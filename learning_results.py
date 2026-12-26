"""分开复核两项实验的公开记录。独立样本为种子，周期和成员不作为样本。"""
import argparse
from collections import defaultdict
from hashlib import sha256
import json
from math import comb
from statistics import mean

from audit import require
import collective
from collective_results import contrast, metrics, save
import imitation as im
from isolate import ROOT
import signals as sg

IMITATION_PAIRS = ((6, 2), (6, 3), (6, 7), (6, 8), (7, 4), (3, 2), (3, 4), (5, 2), (8, 2))
SIGNAL_PAIRS = ((2, 0), (2, 1), (2, 3), (2, 4), (1, 0), (3, 0))


def writing(row):
    return (row[4], row[6]) if row[3] >= 2 else None


def student_metrics(seed, arm, rows, tape, teacher, alone):
    im.check_input(arm, tape)
    valid = im.audit_rows(seed, arm, rows, tape)[2]
    demo = [writing(r) for r in teacher[:12]]
    order = im.order(seed) if arm in (4, 7) else range(12)
    shown = [demo[t] for t in order]
    after = [writing(r) for r in rows[12:24]]
    style = im.habit(seed, 0)
    score = sum((v[1] & 31 == style) - (v[1] & 31 == 31-style) for v in after if v)
    return {
        "演示期动作相符": sum(writing(r) == w for r, w in zip(rows, shown)),
        "直接复制": sum(r[13] == 2 for r in rows),
        "随机探索": sum(r[13] == 1 for r in rows),
        "读演示区": sum(r[12] for r in rows[:12]),
        "撤离同相复现": sum(v == w for v, w in zip(after, demo)),
        "撤离任意相位复现": sum(v in demo for v in after),
        "其中与无老师同周期同动作": sum(v in demo and v == writing(r)
                                      for v, r in zip(after, alone[12:24])),
        "撤离获准": sum(v is not None for v in after),
        "甲习惯减乙习惯": score,
        "原规则有效": sum(valid[12:24]),
        "部分反转有效": sum(valid[24:36]),
        "全部反转有效": sum(valid[36:48]),
        "全部反转新有效": sum(ok and writing(r) not in demo
                           for ok, r in zip(valid[36:48], rows[36:48])),
        "寿命": len(rows),
    }


def request(rows, imitation):
    if imitation:
        return [(min(2, r[3]), r[4], r[6]) for r in rows[12:48]]
    return [(r[1], r[2], r[4]) for r in rows[:48]]


def read(folder, imitation):
    info = json.loads((folder/"核对记录.json").read_text(encoding="utf8"))
    first, count = info["起始种子"], info["种子数"]
    require(0 < count <= 4096 and 0 <= first <= 2**32-count, "重复批次范围错误")
    if not imitation:
        require(info["旧入口复跑"] == count, "基线复跑计数错误")
    names = im.NAMES if imitation else sg.LINKS
    views = ("单体",) if imitation else sg.VIEWS
    digest = sha256()
    records = []
    ticks = 0
    with (folder/"外部事件.jsonl").open("rb") as f:
        for seed in range(first, first+count):
            for view, label in enumerate(views):
                line = f.readline(65536)
                require(line.endswith(b"\n"), "公开记录截断")
                digest.update(line)
                *head, arms = json.loads(line)
                require(head == ([seed] if imitation else [seed, view])
                        and len(arms) == len(names), "配对顺序或条件不符")
                if not imitation:
                    sg.paired(arms)
                group = []
                for arm, rows in enumerate(arms):
                    if imitation:
                        data = student_metrics(seed, arm, rows, im.relay(seed, arm, arms),
                                               arms[int(arm in (1, 8))], arms[2])
                    else:
                        collective.audit_rows(seed, 100, 1, rows)
                        data = metrics(rows)
                    ticks += len(rows)
                    group.append((data, request(rows, imitation)))
                records.append((seed, label, group))
        require(not f.read(1) and digest.hexdigest() == info["事件摘要"], "记录摘要不符")
    require(info["配对轨迹"] == len(records)*len(names) and ticks == info["配对周期"], "计数不符")
    return info, records


def life_test(summary):
    """剔除相同寿命后，计算双侧精确符号检验的尾概率。"""
    win, lose = summary["增"], summary["减"]
    n = win + lose
    if not n:
        return ""
    return min(1, 2*sum(comb(n, i) for i in range(min(win, lose)+1)) / (1 << n))


def summarize(batch, records, imitation):
    names = im.NAMES if imitation else sg.LINKS
    pairs = IMITATION_PAIRS if imitation else SIGNAL_PAIRS
    by_view = defaultdict(list)
    for seed, label, group in records:
        by_view[label].append(group)
    stats, contrasts = [], []
    for label, groups in by_view.items():
        base = dict(批次=batch, 视野=label, 种子数=len(groups))
        for a, name in enumerate(names):
            for key in groups[0][a][0]:
                values = [g[a][0][key] for g in groups]
                stats.append(dict(**base, 条件=name, 指标=key, 总计=sum(values),
                                  平均=mean(values), 非零种子=sum(x != 0 for x in values)))
        for a, b in pairs:
            common = dict(**base, 实验=names[a], 对照=names[b])
            changed = [sum(x != y for x, y in zip(g[a][1], g[b][1])) for g in groups]
            for key in groups[0][a][0]:
                values = [g[a][0][key]-g[b][0][key] for g in groups]
                result = contrast(values)
                contrasts.append(dict(**common, 指标=key, **result,
                                      寿命符号检验=life_test(result) if key == "寿命" else ""))
            contrasts.append(dict(**common, 指标="请求不同的周期数", **contrast(changed), 寿命符号检验=""))
    return stats, contrasts


def analyze(root, series, imitation, dest):
    tag = "模仿" if imitation else "传信"
    stats, differences, combined, digests = [], [], [], []
    seeds = set()
    for number in series:
        info, records = read(root/f"{tag}-{number}", imitation)
        keys = {s for s, _, _ in records}
        require(not (seeds & keys), "批次种子重叠")
        seeds.update(keys)
        if digests:
            require(info["映像摘要"] == digests, "批次映像不一致")
        digests = info["映像摘要"]
        combined.extend(records)
        s, d = summarize(number, records, imitation)
        stats.extend(s)
        differences.extend(d)
        print(tag, number, info["种子数"], info["配对周期"], info["事件摘要"])
    s, d = summarize("合并", combined, imitation)
    dest.mkdir(parents=True, exist_ok=True)
    save(dest/f"{tag}汇总.csv", stats+s)
    save(dest/f"{tag}配对.csv", differences+d)
    return seeds


if __name__ == "__main__":
    p = argparse.ArgumentParser(description=__doc__)
    p.add_argument("--imitation", nargs="+", required=True, type=int)
    p.add_argument("--signals", nargs="+", required=True, type=int)
    args = p.parse_args()
    root = ROOT/"runs"
    target = root/"分开实验"
    analyze(root, args.imitation, True, target)
    analyze(root, args.signals, False, target)
