"""一个对外身份。每个条件独占一个无设备分区，完整运行至余寿为零。"""
import argparse
from hashlib import sha256
import json
from struct import Struct

from audit import available, require
from isolate import build, isolated, ROOT
from study import landscape

LEVEL = {1: 0, 3: 4, 100: 16}
NAMES = ("随机候选", "等权表决", "少数探索")
HEADER = Struct("<6I48s")
# 总指令、外部操作、地址、前值、后值、补给、余寿、余池、扰动、有低票项、选中低票
EVENT = Struct("<H10B")


def mode(size, arm):
    require(size in LEVEL and arm in range(3), "未知规模或条件")
    return LEVEL[size] + arm


def jump(seed, t):
    """仅复算独立的探索开关，不生成、读取或回推成员提案。"""
    mask = 2**32-1
    x = (seed ^ ((2*t+2)*0x9e3779b9)) & mask
    while True:
        z = ((x ^ (x>>16))*0x7feb352d) & mask
        z = ((z ^ (z>>15))*0x846ca68b) & mask
        z ^= z>>16
        if z >= 2**32 % 100:
            return z % 100 < 15
        x = (x+1) & mask


def audit_rows(seed, size, arm, rows, observed=True):
    mode(size, arm)
    require(0 <= seed < 2**32 and 48 <= len(rows) <= 96, "种子或周期数错误")
    life = pool = 48
    fuel = 768*size
    hits = [0, 0, 0]
    cells = bytearray.fromhex(landscape(seed))
    for t, row in enumerate(rows):
        require(len(row) == 11 and all(type(x) is int and 0 <= x <= 255 for x in row[1:]),
                "事件格式错误")
        spent, kind, addr, old, new, gain, left, bank, pulse, choice, lower = row
        require(life and type(spent) is int and size <= spent <= min(fuel, 8*size), "调度越界")
        require(choice in (0, 1) and 0 <= lower <= choice, "表决标记越界")
        require((observed and size > 1 and kind) or not choice, "不应有低票候选")
        if arm == 1:
            require(not lower, "最高票规则误选低票项")
        if arm == 2:
            require(lower == (choice and jump(seed, t)), "探索开关不符")
        period = 1 if life <= 16 else 4 if life <= 32 else 8
        require(pulse == (life < 48 and t % period == 0), "扰动不符")
        if t == 16:
            cells[:] = bytes.fromhex(landscape(seed ^ 0xa5a5a5a5))
        k = t % 16
        cells[k] = (cells[k]+1) % 256
        cells[16+k] ^= cells[(k+1) % 16]
        cells[32+k] = (cells[32+k]+cells[16+(k+3) % 16]) % 256
        ok = available(t+3*(t >= 16), addr)
        reward = 0
        if not kind:
            require(spent == 8*size and not (addr or old or new), "空转异常")
        elif kind == 1:
            require(addr < 64 and not ok and not (old or new), "拒绝写入格式错误")
        else:
            require(kind == 2 and ok and cells[addr] == old, "越权写入或原值不符")
            zone, off = divmod(addr, 16)
            peer = cells[zone*16+(off+1) % 16]
            if old != new and ((new ^ peer) >> 6) == (3 if t >= 32 else 0):
                reward = min((8, 4, 2, 1)[min(3, hits[zone])], pool, 96-life)
                hits[zone] += int(reward > 0)
            cells[addr] = new
        fuel -= spent
        pool -= reward
        life += reward-1
        require((gain, left, bank) == (reward, life, pool), "寿命或补给账不符")
    require(life == 0 and len(rows)+pool == 96, "未运行至自然终止")
    return fuel, bytes(cells)


def decode(raw, seed, size, arm, observed):
    require(len(raw) == 65536, "报告长度异常")
    stamp, key, config, flag, count, fuel, final = HEADER.unpack_from(raw)
    require((stamp, key, config, flag) == (0x41524331, seed, mode(size, arm), int(observed)),
            "入口自检或配置错误")
    require(48 <= count <= 96, "周期总数错误")
    end = HEADER.size+count*EVENT.size
    require(not any(raw[end:]), "非公开字段未清零")
    rows = [list(row) for row in EVENT.iter_unpack(raw[HEADER.size:end])]
    require(audit_rows(seed, size, arm, rows, observed) == (fuel, final), "终态不符")
    return rows


def trial(image, seed, size, arm, observed=True):
    return decode(isolated(image, seed, mode(size, arm), 96), seed, size, arm, observed)


def paired(arms):
    """没有不同票级时三组同抽。第一次改选低票前，两种表决轨迹必须相同。"""
    random, vote, explore = arms
    for a, b in zip(random, vote):
        require(a[9] == b[9], "随机对照分歧前候选不符")
        if a[9]:
            break
        require(a == b, "尚无票数差异时发生分歧")
    for a, b in zip(vote, explore):
        require(a[9] == b[9] and a[0] == b[0] and a[8] == b[8], "表决分歧前条件不符")
        if b[10]:
            break
        require(a == b, "第一次探索前发生分歧")
    else:
        require(vote == explore, "无探索时提前终止")


def run(folder, start, count, verify):
    require(0 < count <= 10000 and 0 <= start <= 2**32-count, "种子范围不符")
    image = build(collective=True, observe=True)
    off = build(collective=True) if verify else None
    folder.mkdir(parents=True, exist_ok=False)
    temp = folder/"核对中.jsonl"
    digest = sha256()
    total = 0
    with temp.open("xb") as log:
        for i, seed in enumerate(range(start, start+count), 1):
            for size in (3, 100):
                arms = []
                for arm in range(3):
                    rows = trial(image, seed, size, arm)
                    if verify:
                        blind = trial(off, seed, size, arm, False)
                        require([r[:9]+[0, 0] for r in rows] == blind, "观测改变了公开轨迹")
                    arms.append(rows)
                    total += len(rows)
                paired(arms)
                line = json.dumps([seed, size, arms], separators=(",", ":")).encode("ascii")+b"\n"
                digest.update(line)
                log.write(line)
            if i % 128 == 0:
                print("完成配对", i, "/", count, flush=True)
    temp.rename(folder/"外部事件.jsonl")
    info = dict(起始种子=start, 种子数=count, 核对观测开关=verify, 每侧轨迹=count*6,
                每侧周期=total, 事件摘要=digest.hexdigest(), 来宾摘要=sha256(image).hexdigest())
    (folder/"核对记录.json").write_text(json.dumps(info, ensure_ascii=False, indent=2), encoding="utf8")
    print(info)


if __name__ == "__main__":
    parser = argparse.ArgumentParser(description=__doc__)
    parser.add_argument("--series", type=int, required=True)
    parser.add_argument("--start", type=int, default=10000)
    parser.add_argument("--count", type=int, default=8)
    parser.add_argument("--verify", action="store_true")
    args = parser.parse_args()
    require(1 <= args.series < 2**32, "编号越界")
    run(ROOT/"runs"/f"群体-{args.series}", args.start, args.count, args.verify)
