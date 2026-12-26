"""独立断链检查。每次只让一名父代不接收示范，比较子代及更远后代。
原四条谱系的输入和记录保持不变。相同公开输入的确定性分支合并。
"""
import argparse
from collections import Counter
from hashlib import sha256
import json

from audit import require
from collective_results import save
from isolate import ROOT
from learning_results import request
import lineage as ln
import protocol as pr
from trio_results import lineage_case


def check(img, seed, entries):
    lineage_case(seed, entries)
    counts = Counter()
    n = ln.GENERATIONS
    for arm in range(1, 4):
        group = [r[-1] for r in entries[arm*n:(arm+1)*n]]
        for cut in range(1, n-1):
            # 完全新生组的同代轨迹仅用于判等。确实需要分支时在新分区重建。
            original = group[cut]
            ref = entries[cut][-1]
            counts[arm, 2, "可检验"] += 1
            if ln.transmit(seed, cut+1, arm, original) == ln.transmit(seed, cut+1, arm, ref):
                continue
            alternative = pr.pair(ln.trial, img, 2, seed, cut, ln.EMPTY)
            require(alternative == ref, "断链父代复跑不匹配")
            counts[arm, 2, "复跑对数"] += 1
            counts[arm, 2, "复跑周期"] += len(alternative)
            for gen in range(cut+1, n):
                distance = gen-cut+1
                normal = ln.transmit(seed, gen, arm, group[gen-1])
                changed = ln.transmit(seed, gen, arm, alternative)
                if normal == changed:
                    break
                alternative = pr.pair(ln.trial, img, 2, seed, gen, changed)
                actual = group[gen]
                counts[arm, distance, "复跑对数"] += 1
                counts[arm, distance, "复跑周期"] += len(alternative)
                counts[arm, distance, "输入改变"] += 1
                counts[arm, distance, "撤离后请求改变"] += int(
                    request(actual, True)[:24] != request(alternative, True)[:24])
                counts[arm, distance, "寿命改变"] += int(len(actual) != len(alternative))
                for field, start in (("原环境", 12), ("换址", 24)):
                    a, b = [sum(r[8]>0 for r in rows[start:start+12]) for rows in (actual, alternative)]
                    # 两个窗口每库至多十二次有效改写，资源上限不约束，获补和有效等价。
                    counts[arm, distance, field+"增"] += int(a>b)
                    counts[arm, distance, field+"减"] += int(a<b)
                    counts[arm, distance, field+"差"] += a-b
    return counts


def run(root, series):
    img = ln.images()
    all_counts, seen, out = Counter(), set(), []
    def append(batch, counts, n):
        fields = ("复跑对数", "复跑周期", "输入改变", "撤离后请求改变", "寿命改变",
                  "原环境增", "原环境减", "原环境差", "换址增", "换址减", "换址差")
        for a in range(1, 4):
            for d in range(2, ln.GENERATIONS):
                out.append(dict(批次=batch, 条件=ln.NAMES[a], 跨越传递次数=d, 可检验=n*(ln.GENERATIONS-d),
                                **{field:counts[a, d, field] for field in fields}))

    for number in series:
        folder = root/f"{ln.TAG}-{number}"
        info = json.loads((folder/"核对记录.json").read_text(encoding="utf8"))
        require([sha256(v).hexdigest() for v in img] == info["映像摘要"], "分支的来宾版本不同")
        local = Counter()
        for seed, entries in pr.read(folder, ln.SIZE):
            require(seed not in seen, "谱系重叠")
            seen.add(seed)
            local.update(check(img, seed, entries))
        all_counts.update(local)
        append(number, local, info["种子数"])
        print("已核对断链", number, info["种子数"], flush=True)
    append("合并", all_counts, len(seen))
    dest = root/"三项实验"
    dest.mkdir(exist_ok=True)
    save(dest/"谱系断链.csv", out)
    print([r for r in out if r["批次"]=="合并" and r["输入改变"]])


if __name__ == "__main__":
    p = argparse.ArgumentParser(description=__doc__)
    p.add_argument("series", nargs="+", type=int)
    run(ROOT/"runs", p.parse_args().series)
