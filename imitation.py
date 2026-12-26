"""老师不接收学生信息。教师分区结束后，只把已核算的前十二次公开动作或环境结果交给学生。"""
import argparse
import ctypes as c
from hashlib import sha256
import json
from struct import Struct

from audit import available, require
from isolate import ROOT, build, isolated
from study import landscape

NAMES = ("老师甲", "老师乙", "无老师", "只观察", "乱序观察", "只见环境",
         "模仿甲", "乱序模仿", "模仿乙")
HEADER, ROW = Struct("<6I48s"), Struct("<14B")
BLANK = bytes(12*18)


def draw(seed, lane, bound):
    mask = 2**32-1
    x = (seed ^ ((lane+1)*0x9e3779b9)) & mask
    while True:
        z = ((x ^ (x>>16))*0x7feb352d) & mask
        z = ((z ^ (z>>15))*0x846ca68b) & mask
        z ^= z>>16
        if z >= 2**32 % bound:
            return z % bound
        x = (x+1) & mask


def habit(seed, teacher):
    value = 1+draw(seed, 100, 30)
    return value if teacher == 0 else 31-value


def order(seed):
    """无固定点的单环乱序。每个公开动作恰好出现一次。"""
    perm = list(range(12))
    for i in range(11, 0, -1):
        j = draw(seed, 200+i, i)
        perm[i], perm[j] = perm[j], perm[i]
    return perm


def visible_world(seed, t, cells):
    k = t % 12 if t < 36 else t-36
    if k == 0:
        key = seed if t < 24 else seed ^ (0xa5a5a5a5 if t == 24 else 0x3c3c3c3c)
        cells[:] = bytes.fromhex(landscape(key))
    i = k % 16
    cells[i] = (cells[i]+1) % 256
    cells[16+i] ^= cells[(i+1) % 16]
    cells[32+i] = (cells[32+i]+cells[16+(i+3) % 16]) % 256
    return k + 3*(t >= 24)


def relay(seed, arm, previous):
    if arm < 3:
        return BLANK
    frames = []
    cells = bytearray()
    for t, row in enumerate(previous[int(arm == 8)][:12]):
        visible_world(seed, t, cells)
        addr, value = row[4], row[6]
        require(row[3] == 2 and addr == t and cells[addr] == row[5], "教师公开序列异常")
        cells[addr] = value
        if arm == 5:
            frames.append(bytes(2) + cells[:16])
        else:
            surface = bytearray(16)
            surface[addr] = value
            frames.append(bytes((addr, value) if arm >= 6 else (0, 0)) + surface)
    indexes = order(seed) if arm in (4, 7) else range(12)
    return b"".join(frames[j] for j in indexes)


def audit_rows(seed, arm, rows, tape, observed=True, *, early=False):
    require(len(tape) == 216 and 0 <= seed < 2**32 and arm in range(9), "入口不符")
    require(48 <= len(rows) <= 96, "寿命越界")
    cells = bytearray()
    life, pool, fuel, hits = 48, 0, 768, [0]*3
    eligible = []
    for t, row in enumerate(rows):
        require(len(row) == 14 and all(type(v) is int and 0 <= v <= 255 for v in row),
                "公开记录格式错误")
        clock = visible_world(seed, t, cells)
        time, who, cost, kind, addr, old, new, dest, gain, rest, bank, pulse, reads, reflex = row
        require(life and (time, who, dest) == (t, 0, 0) and 1 <= cost <= min(8, fuel), "调度错误")
        require(reads <= cost and (observed or not reads), "读计数错误")
        if t == (0 if early else 12):
            pool = 48
        period = 1 if life <= 16 else 4 if life <= 32 else 8
        require(pulse == (life < 48 and t % period == 0), "生存扰动错误")
        origin = 0
        if arm < 2:
            i = (t % 12 if t < 36 else t-36) % 16
            value = (cells[(i+1) % 16] & 192) | habit(seed, arm)
            if value == cells[i]:
                value ^= 32
            require((kind, addr, new, cost, reads) == (2, i, value, 8, 0), "固定教师动作不符")
        elif t < 12:
            q = draw(seed, 3*t, 100)
            if q < 15:
                origin = 1
                i, v = draw(seed, 3*t+1, 64), draw(seed, 3*t+2, 256)
                permit = available(clock, i)
                require((kind, addr, new) == (2 if permit else 1, i, v if permit else 0), "探索不符")
            elif q < 75 and arm >= 6:
                origin = 2
                require((kind, addr, new) == (2, *tape[t*18:t*18+2]), "复制与可见动作不符")
        require(reflex == (origin if observed else 0), "动作来源不符")
        ok = available(clock, addr)
        reward, valid = 0, False
        if not kind:
            require(cost == 8 and not (addr or old or new), "空转异常")
        elif kind == 1:
            require(addr < 64 and not ok and not (old or new), "拒绝请求异常")
        else:
            require(kind in (2, 3) and ok and cells[addr] == old, "未获准或原值不符")
            zone, i = divmod(addr, 16)
            peer = cells[zone*16+(i+1) % 16]
            reverse = t >= 36 or (t >= 24 and addr % 2 == 1)
            valid = old != new and (new ^ peer) >> 6 == 3*reverse
            if valid:
                reward = min((8, 4, 2, 1)[min(3, hits[zone])], pool, 96-life)
                hits[zone] += int(reward > 0)
            cells[addr] = new
        eligible.append(int(valid))
        fuel -= cost
        pool -= reward
        life += reward-1
        require((gain, rest, bank) == (reward, life, pool), "补给账目不符")
        if t == 11 and not early:
            require((life, pool, hits) == (36, 0, [0, 0, 0]), "演示阶段污染独立测试资源")
    require(life == 0 and len(rows)+pool == 96, "提前终止")
    return fuel, bytes(cells), eligible


def check_input(arm, tape):
    require(arm in range(9), "未知条件")
    require(type(tape) is bytes and len(tape) == 216 and (arm >= 3 or tape == BLANK), "演示输入错误")
    for t in range(12):
        addr, value, *scene = tape[18*t:18*(t+1)]
        if arm < 6:
            require(not addr and not value, "观察组不得接收复制指令")
        else:
            require(addr < 12 and value and scene[addr] == value and sum(scene) == value,
                    "复制动作与公开画面不符")
    if arm >= 6:
        require(sorted(tape[::18]) == list(range(12)), "动作缺失或重复")


def trial(image, seed, arm, tape=BLANK, observed=True):
    check_input(arm, tape)

    class PublicInput:
        @staticmethod
        def prepare(private, public):
            c.memmove(public, tape, 216)

        @staticmethod
        def finish(private, report):
            pass

    raw = isolated(image, seed, 16 if arm == 8 else arm, 96, transfer=PublicInput())
    require(len(raw) == 65536, "报告长度异常")
    tag, key, config, flag, count, fuel, final = HEADER.unpack_from(raw)
    require((tag, key, config, flag) == (0x41524931, seed, arm, int(observed)), "标识错误")
    end = HEADER.size + count*ROW.size
    require(48 <= count <= 96 and not any(raw[end:]), "记录范围不符")
    rows = [list(r) for r in ROW.iter_unpack(raw[HEADER.size:end])]
    require(audit_rows(seed, arm, rows, tape, observed)[:2] == (fuel, final), "终态不符")
    return rows


def run(folder, start, count):
    require(0 < count <= 4096 and 0 <= start <= 2**32-count, "种子越界")
    on, off = [build(imitation=True, observe=v) for v in (True, False)]
    folder.mkdir(parents=True, exist_ok=False)
    temp = folder/"核对中.jsonl"
    digest = sha256()
    ticks = 0
    with temp.open("xb") as log:
        for i, seed in enumerate(range(start, start+count), 1):
            arms = []
            for arm in range(len(NAMES)):
                tape = relay(seed, arm, arms)
                rows = trial(on, seed, arm, tape)
                blind = trial(off, seed, arm, tape, False)
                require([r[:12]+[0, 0] for r in rows] == blind, "观测改变了公开行为")
                arms.append(rows)
                ticks += len(rows)
            line = json.dumps([seed, arms], separators=(",", ":")).encode("ascii")+b"\n"
            digest.update(line)
            log.write(line)
            if i % 64 == 0:
                print("已核对模仿", i, "/", count, flush=True)
    temp.rename(folder/"外部事件.jsonl")
    info = dict(起始种子=start, 种子数=count, 配对轨迹=count*len(NAMES), 配对周期=ticks,
                事件摘要=digest.hexdigest(), 映像摘要=[sha256(v).hexdigest() for v in (on, off)])
    (folder/"核对记录.json").write_text(json.dumps(info, ensure_ascii=False, indent=2), encoding="utf8")
    print(info)


if __name__ == "__main__":
    p = argparse.ArgumentParser(description=__doc__)
    p.add_argument("--series", type=int, required=True)
    p.add_argument("--start", type=int, default=20000)
    p.add_argument("--count", type=int, default=8)
    args = p.parse_args()
    require(1 <= args.series < 2**32, "编号越界")
    run(ROOT/"runs"/f"模仿-{args.series}", args.start, args.count)
