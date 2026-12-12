"""在独立虚拟分区中做同种子配对实验。"""
import argparse
import hashlib
import json
from pathlib import Path

from audit import audit
from isolate import build, isolated

GROUPS = {"单体": 0, "同构群体": 2, "混合群体": 10}


def experiment(image, seed, mode, ticks):
    raw = isolated(image, seed, mode, ticks)
    report = audit(raw, seed, mode, ticks)
    report["映像摘要"] = hashlib.sha256(image).hexdigest()
    report["报告摘要"] = hashlib.sha256(raw).hexdigest()
    return report


def main():
    parser = argparse.ArgumentParser(description=__doc__)
    parser.add_argument("--seed", type=int, default=0, help="起始种子")
    parser.add_argument("--count", type=int, default=8, help="连续种子数，最多一百二十八")
    parser.add_argument("--ticks", type=int, default=128, help="时间上限，最多二百五十六")
    parser.add_argument("--group", choices=GROUPS, help="默认运行全部组织形式")
    parser.add_argument("--extended", action="store_true", help="切换基础运算组合")
    parser.add_argument("--no-grants", action="store_true", help="关闭周期补给")
    parser.add_argument("--save", type=Path, help="新建逐行记录文件，拒绝覆盖")
    args = parser.parse_args()
    if not (1 <= args.count <= 128 and 0 <= args.seed <= 2**32-args.count
            and 1 <= args.ticks <= 256):
        parser.error("种子、数量或时间上限超出范围")
    image = build()
    print("来宾映像摘要", hashlib.sha256(image).hexdigest())
    reports = []
    for name in ([args.group] if args.group else GROUPS):
        base = GROUPS[name] | (4 if args.extended else 0) | (16 if args.no_grants else 0)
        diffs = []
        changed = 0
        for seed in range(args.seed, args.seed + args.count):
            a, b = [experiment(image, seed, base | flag, args.ticks) for flag in (0, 1)]
            if a["初态"] != b["初态"]:
                raise ValueError("配对初态不一致")
            reports.extend((a, b))
            diffs.append(b["个体周期合计"] - a["个体周期合计"])
            changed += a["终态"] != b["终态"]
        print(f"{name}，共 {len(diffs)} 对，终态不同 {changed} 对，"
              f"个体周期合计增加 {sum(x > 0 for x in diffs)} 对，"
              f"减少 {sum(x < 0 for x in diffs)} 对，持平 {diffs.count(0)} 对，"
              f"平均差 {sum(diffs)/len(diffs):+.3f}")
    if args.save:
        with args.save.open("x", encoding="utf-8", newline="\n") as f:
            for report in reports:
                print(json.dumps(report, ensure_ascii=False, separators=(",", ":")), file=f)
    print(f"共 {len(reports)} 次独立运行，公开事件复核及回滚重演均通过。")


if __name__ == "__main__":
    main()
