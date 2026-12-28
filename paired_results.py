"""共同的配对核算。先按独立种子或完整群落汇总，不把重复世代当独立样本。"""
from collections import Counter
from hashlib import sha256
import json

from audit import require
from collective_results import contrast, save
from isolate import ROOT
import protocol as pr

DEST = ROOT/"runs"/"模块汇总"


def verified(tag, n, size, images, seen):
    folder = ROOT/"runs"/f"{tag}-{n}"
    info = json.loads((folder/"核对记录.json").read_text(encoding="utf8"))
    require(info["映像摘要"]==[sha256(x).hexdigest() for x in images], "编译映像不符")
    for seed, entries in pr.read(folder, size):
        require(seed not in seen, "重复群落或种子")
        seen.add(seed)
        yield seed, entries
    print(tag, n, info["配对轨迹"], info["配对周期"], info["事件摘要"], flush=True)


def facts(rows, ok, start):
    return Counter(个体=1, 存活=len(rows), 预算消耗=sum(r[2] for r in rows),
                   接收期补给=sum(r[8] for r in rows[start-12:start]),
                   原址有效=sum(ok[start:start+12]), 换址有效=sum(ok[start+12:start+24]),
                   原址等待=wait(ok[start:start+12]), 换址等待=wait(ok[start+12:start+24]))


def wait(window):
    return next((j+1 for j, v in enumerate(window) if v), 13)


def behavior(rows, start):
    # 只比较外部可见的请求。被拒只有地址，不把世界旧值和奖励差异当作动作差异。
    return [(r[3], r[4], r[6]) for r in rows[start:start+24]]


def joint(parts):
    result = Counter()
    for r in parts:
        result.update(r)
    return result


def paired(values):
    # 各独立单位的非零差异做双侧符号检验。大样本分母仍用整数幂。
    p = contrast(values)
    n = p["增"]+p["减"]
    k = min(p["增"], p["减"])
    term = total = 1
    for i in range(1, k+1):
        term = term*(n-i+1)//i
        total += term
    p["双侧符号概率"] = min(1., (2*total)/(1<<n))
    return p


def write_tables(prefix, totals, comparisons, other=None):
    DEST.mkdir(parents=True, exist_ok=True)
    save(DEST/(prefix+"汇总.csv"), totals)
    save(DEST/(prefix+"配对.csv"), comparisons)
    if other:
        save(DEST/(prefix+"变化.csv"), other)


def adjustments(comparisons):
    """传入同一预定检验族，对双侧符号检验逐步校正。"""
    ranked = sorted(comparisons, key=lambda r:r["双侧符号概率"])
    floor = 0.0
    for i, r in enumerate(ranked):
        floor = max(floor, min(1., r["双侧符号概率"]*(len(ranked)-i)))
        r["族内校正"] = floor


def tables(groups, meta, names, pairs, keys, totals, comparisons):
    for a, name in names.items():
        total = joint(g[a] for g in groups)
        totals.append(dict(**meta, 独立单位=len(groups), 条件=name, **total))
    for a, b in pairs:
        for key in keys:
            diffs = [g[a][key]/g[a]["个体"]-g[b][key]/g[b]["个体"] for g in groups]
            comparisons.append(dict(**meta, 独立单位=len(groups), 条件=names[a], 对照=names[b],
                                    指标=key, **paired(diffs), 族内校正=""))
