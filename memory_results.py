"""仅核算公开事件。既不导入实验启动器，也不打开个体存储。"""
import argparse
from collections import Counter, defaultdict
import csv
from math import sqrt
from pathlib import Path
from statistics import mean, stdev

from public import GROUPS, MEMORY, check, records


def reconstruct(parts):
    """重演外部世界，同一请求在结算前按右邻高位分为原关系、相反关系或其他。"""
    previous = None
    for p in parts:
        _, _, _, g, arm, _, shift, rule, _, start, rows, end = p
        n = 3 if g else 1
        if previous:
            check(previous[:5] == start[:5])
            if start[0] not in ((12, 24, 36) if arm < 8 else (16,)):
                check(previous[5] == start[5])
        else:
            check(start[:5] == [0, [48]*n, 48*n, 768*n, [[0]*3 for _ in range(n)]])
        life, pool, fuel = start[1][:], start[2], start[3]
        cells, hits = bytearray.fromhex(start[5]), [h[:] for h in start[4]]
        idx = 0
        for t in range(start[0], end[0]):
            k = (t if arm >= 8 else t - min(3, t//12)*12) % 16
            cells[k] = (cells[k]+1) % 256
            cells[k+16] ^= cells[(k+1) % 16]
            cells[k+32] = (cells[k+32]+cells[16+(k+3) % 16]) % 256
            for j in range(n):
                actor = (t+j) % n
                if not life[actor] or not fuel:
                    continue
                check(idx < len(rows))
                r = rows[idx]
                idx += 1
                time, who, cost, kind, addr, old, new, dest, gain, remain, left, pulse = r[:12]
                check((t, actor) == (time, who) and cost <= min(8, fuel))
                check(dest == actor or kind == 3)
                period = 1 if life[actor] <= 16 else 4 if life[actor] <= 32 else 8
                check(pulse == (life[actor] < 48 and t % period == 0))
                check(sum(r[12:16]) <= cost-bool(kind))
                match, reward = None, 0
                bank, offset = divmod(addr, 16)
                allowed = bool((255, 51, 128, 0)[bank] & (1 << ((t+shift) % 8)))
                if kind:
                    check(allowed == (kind >= 2))
                if kind >= 2:
                    check(cells[addr] == old)
                    peer = cells[16*bank+(offset+1) % 16]
                    if new != old:
                        match = (new ^ peer) >> 6
                        if match == (0 if rule == 1 else 3) and life[dest]:
                            reward = min(pool, 96-life[dest], (8, 4, 2, 1)[min(3, hits[who][bank])])
                            hits[who][bank] += int(reward > 0)
                    cells[addr] = new
                life[dest] += reward
                life[who] -= 1
                pool -= reward
                fuel -= cost
                check((gain, remain, left) == (reward, life[who], pool))
                yield r, match
        check(idx == len(rows) and [life, pool, fuel, hits, cells.hex()] == end[1:])
        previous = end


def metrics(parts):
    arm, n = parts[0][4], len(parts[0][9][1])
    births = [p[9][0] for p in parts if p[8]]
    ages, ended, received = Counter(), set(), set()
    exposure, old_actions = Counter(), set()
    cost, steps, changed, reuse, invalid_repeat = 0, 0, 0, 0, 0
    for r, relation in reconstruct(parts):
        t, i, spent, kind, addr, old, new, dest, gain, life = r[:10]
        birth = max(b for b in births if b <= t)
        ages[birth, i] += 1
        if not life:
            ended.add((birth, i))
        if gain:
            received.add((birth, dest))
        cost += spent
        steps += 1
        changed += old != new
        if arm >= 8 or t >= 48:
            continue
        phase = t//12
        exposure["grant", phase] += int(gain > 0)
        exposure["old", phase] += relation == 0
        exposure["new", phase] += relation == 3
        if phase == 2:
            exposure["adapt", t//6] += int(relation == 3)-int(relation == 0)
        signature = i, kind, addr, new, dest
        if phase == 1 and gain:
            old_actions.add(signature)
        if phase == 2 and signature in old_actions and not gain:
            invalid_repeat += 1
        if phase == 3 and signature in old_actions and gain:
            reuse += 1
    check(len(ages) == len(births)*n and len(ended) == n and not any(parts[-1][11][1]))
    result = dict(个体数=len(ages), 已终止=len(ended), 暂停=len(ages)-len(ended),
                  终止个体平均周期=mean(ages[k] for k in ended), 每任观测周期=steps/len(ages),
                  每位置周期=steps/n, 谱系周期=steps, 计算量=cost, 每千计算量周期=1000*steps/cost,
                  每任获补给比例=100*len(received)/len(ages), 实际改写=changed)
    if arm < 8:
        scale = 100/(12*n)
        for phase, name in enumerate(("探索", "迁移", "冲突段", "恢复段")):
            result[name+"补给率"] = scale*exposure["grant", phase]
        result["复用率"] = scale*reuse
        result["冲突段无收益旧操作率"] = scale*invalid_repeat
        result["适应变化"] = 2*scale*(exposure["adapt", 5]-exposure["adapt", 4])
        result["选择变化"] = scale*(exposure["old", 3]-exposure["new", 3]
                                   -exposure["old", 2]+exposure["new", 2])/2
    return result


def load(path):
    tracks = defaultdict(list)
    series = set()
    for _, p in records(path):
        check(p[0] == 3)
        series.add(p[1])
        tracks[p[2], p[3], p[4]].append(p)
    seeds = sorted({s for s, _, _ in tracks})
    check(len(series) == 1 and seeds and len(seeds) % 8 == 0)
    check(seeds == list(range(seeds[0], seeds[0]+len(seeds))))
    check(len(tracks) == len(seeds)*3*len(MEMORY))
    return seeds, tracks


def prefix(parts, end):
    return [r for p in parts for r in p[10] if r[0] < end]


def verify_plan(seeds, tracks):
    for g in range(3):
        for s in seeds:
            arms = [tracks[s, g, a] for a in range(len(MEMORY))]
            for a, parts in enumerate(arms):
                fresh = [p[9][0] for p in parts if p[8]]
                check(fresh == ([0, 12, 24, 36] if a == 2 else [0, 16, 32] if 8 <= a < 12 else [0]))
                if a < 8:
                    check(prefix(parts, 12) == prefix(arms[0], 12))
                    worlds = [p[9][5] for p in parts if p[9][0] in (0, 12, 24, 36)]
                    check(len(worlds) == 4 and len(set(worlds[1:])) == 1 and worlds[0] != worlds[1])
                for p in parts:
                    t, u = p[9][0], p[11][0]
                    if a < 8:
                        stage = min(t//12, 3)
                        rev = (stage == 2 and a not in (4, 5)) or (stage == 3 and a in (6, 7))
                        check(p[7] == 1+rev and p[6] == (0, 7, 3, 7)[stage])
                        check(stage == 3 or u <= 12*(stage+1))
                    else:
                        check(p[7] == 1+(t >= 32) and not any(t < k < u for k in (16, 32)))
                        if a in (8, 9, 12):
                            check(p[6] == (3 if t >= 16 else 0))
                    if a not in (9, 11) or t < 16:
                        check(p[5] == s)
            for a, b, end in ((0, 4, 24), (1, 5, 24), (0, 6, 36), (1, 7, 36),
                              (8, 9, 16), (8, 12, 16), (10, 11, 16), (10, 13, 16)):
                check(prefix(arms[a], end) == prefix(arms[b], end))
            for t in (0, 16, 32):
                ps = [next(p for p in parts if p[9][0] == t) for parts in arms[8:]]
                check(ps[2][6] == ps[3][6] == ps[5][6] and ps[1][5] == ps[3][5])
        for j in range(0, len(seeds), 8):
            for t in (0, 16, 32):
                phases = [next(p[6] for p in tracks[s, g, 10] if p[9][0] == t) for s in seeds[j:j+8]]
                check(sorted(phases) == list(range(8)))
        new = [p[5] for s in seeds for p in tracks[s, g, 9] if p[8] and p[9][0]]
        check(len(set(new)) == len(seeds)*2 and set(new).isdisjoint(seeds))


def interval(values):
    m = mean(values)
    margin = 1.96*stdev(values)/sqrt(len(values))
    return f"{m:+.3f}（{m-margin:+.3f} 至 {m+margin:+.3f}）"


def analyze(folder):
    seeds, tracks = load(folder/"外部事件.jsonl")
    verify_plan(seeds, tracks)
    data = {key: metrics(parts) for key, parts in tracks.items()}
    print(len(data), "条完整轨迹，", sum(x["谱系周期"] for x in data.values()), "个时间片")
    with (folder/"逐种子指标.csv").open("w", encoding="utf-8-sig", newline="") as f:
        csvout = csv.writer(f)
        fields = list(data[seeds[0], 0, 0])
        csvout.writerow(["种子", "组织", "条件", *fields])
        for (s, g, a), values in sorted(data.items()):
            csvout.writerow([s, GROUPS[g], MEMORY[a], *(values.get(k, "") for k in fields)])
    for g, group in enumerate(GROUPS):
        print(group)
        for a, name in enumerate(MEMORY):
            keys = ["每位置周期", "终止个体平均周期", "每千计算量周期", "每任获补给比例"]
            if a < 8:
                keys += ["迁移补给率", "冲突段补给率", "恢复段补给率", "复用率", "冲突段无收益旧操作率"]
            print(name, *(round(mean(data[s, g, a][k] for s in seeds), 3) for k in keys))
        for a, b, k in ((0, 2, "每位置周期"), (1, 0, "每位置周期"), (1, 3, "每位置周期"),
                        (0, 2, "迁移补给率"), (1, 3, "迁移补给率"),
                        (0, 4, "适应变化"), (1, 5, "适应变化"),
                        (0, 6, "选择变化"), (1, 7, "选择变化"),
                        (8, 9, "每位置周期"), (10, 11, "每位置周期"),
                        (8, 10, "每位置周期"), (9, 11, "每位置周期"),
                        (8, 12, "每位置周期"), (11, 13, "每位置周期")):
            diff = [data[s,g,a][k]-data[s,g,b][k] for s in seeds]
            print(MEMORY[a]+"减"+MEMORY[b], k, interval(diff))
        for a, b in ((0, 2), (1, 0), (1, 3)):
            unequal = sum(prefix(tracks[s,g,a], 48) != prefix(tracks[s,g,b], 48) for s in seeds)
            print(MEMORY[a]+"与"+MEMORY[b], "前四十八周期外部事件不同", unequal)


if __name__ == "__main__":
    parser = argparse.ArgumentParser(description=__doc__)
    parser.add_argument("--series", type=int, default=1)
    args = parser.parse_args()
    analyze(Path(__file__).resolve().parent / "runs" / f"经验-{args.series}")
