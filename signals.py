"""百成员独立传信实验。只发布一次群体行动和沿用的两个匿名决策标记。"""
import argparse
from hashlib import sha256
import json

from audit import require
from collective import audit_rows, EVENT, HEADER, trial as baseline
from isolate import ROOT, build, isolated

LINKS = ("断开", "自身回传", "固定邻居", "轮换邻居", "中途切断")
VIEWS = ("完整视野", "局部视野")


def trial(image, seed, view, link, observed=True):
    require(view in (0, 1) and link in range(5), "未知视野或连线")
    mode = view*16+link
    raw = isolated(image, seed, mode, 96)
    require(len(raw) == 65536, "报告长度异常")
    tag, key, config, flag, count, fuel, final = HEADER.unpack_from(raw)
    require((tag, key, config, flag) == (0x41525331, seed, mode, int(observed)), "入口自检或配置错误")
    end = HEADER.size + count*EVENT.size
    require(48 <= count <= 96 and not any(raw[end:]), "输出范围异常")
    rows = [list(row) for row in EVENT.iter_unpack(raw[HEADER.size:end])]
    require(audit_rows(seed, 100, 1, rows, observed) == (fuel, final), "终态不符")
    return rows


def paired(arms):
    require(len(arms) == 5 and all(len(r) >= 48 and r[0] == arms[0][0] for r in arms),
            "轨迹不完整或首周期出现跨成员影响")
    require(arms[2][:32] == arms[4][:32], "切断前的公开历史不符")


def run(folder, start, count):
    require(0 < count <= 4096 and 0 <= start <= 2**32-count, "种子范围不符")
    on, off = [build(signals=True, observe=v) for v in (True, False)]
    legacy = build(collective=True, observe=True)
    folder.mkdir(parents=True, exist_ok=False)
    temp = folder/"核对中.jsonl"
    digest = sha256()
    ticks = 0
    with temp.open("xb") as log:
        for i, seed in enumerate(range(start, start+count), 1):
            for view in range(2):
                arms = []
                for link in range(5):
                    rows = trial(on, seed, view, link)
                    blind = trial(off, seed, view, link, False)
                    require([r[:9]+[0, 0] for r in rows] == blind, "观测影响公开行为")
                    if view == link == 0:
                        require(rows == baseline(legacy, seed, 100, 1), "断开组偏离上一代表决入口")
                    arms.append(rows)
                    ticks += len(rows)
                paired(arms)
                line = json.dumps([seed, view, arms], separators=(",", ":")).encode("ascii")+b"\n"
                digest.update(line)
                log.write(line)
            if i % 64 == 0:
                print("已核对传信", i, "/", count, flush=True)
    temp.rename(folder/"外部事件.jsonl")
    info = dict(起始种子=start, 种子数=count, 配对轨迹=count*10, 配对周期=ticks, 旧入口复跑=count,
                事件摘要=digest.hexdigest(), 映像摘要=[sha256(v).hexdigest() for v in (on, off, legacy)])
    (folder/"核对记录.json").write_text(json.dumps(info, ensure_ascii=False, indent=2), encoding="utf8")
    print(info)


if __name__ == "__main__":
    p = argparse.ArgumentParser(description=__doc__)
    p.add_argument("--series", type=int, required=True)
    p.add_argument("--start", type=int, default=30000)
    p.add_argument("--count", type=int, default=8)
    args = p.parse_args()
    require(1 <= args.series < 2**32, "编号越界")
    run(ROOT/"runs"/f"传信-{args.series}", args.start, args.count)
