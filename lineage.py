"""八代、四条独立谱系。所有父代都留在样本中，只有撤离后的固定窗口可以传给下一代。"""
from audit import require
import imitation as im
from isolate import build
import protocol as pr
from study import landscape

TAG = "谱系"
GENERATIONS = 8
NAMES = ("完全新生", "乱序动作", "真实动作", "动作及后果")
SIZE = GENERATIONS*len(NAMES)
EMPTY = bytes(48)


def images():
    return [build(lineage=True, observe=v) for v in (True, False)]


def identity(seed, gen):
    require(0 <= seed < 2**29 and gen in range(GENERATIONS), "谱系范围错误")
    return seed*GENERATIONS+gen


def transmit(seed, gen, arm, parent):
    key = identity(seed, gen)
    require(arm in range(4) and (parent is None) == (gen == 0), "父代来源错误")
    if gen == 0 or arm == 0:
        return EMPTY
    require(len(parent) >= 48 and parent[-1][9] == 0, "父代账目尚未终止")
    indexes = im.order(key) if arm == 1 else range(12)
    frames = []
    for j in indexes:
        row = parent[j+12]
        require(row[0] == j+12 and not row[13], "父代记录含替换动作")
        frames.append(bytes((row[3], row[4], row[6], row[5] if arm == 3 else 0)))
    return b"".join(frames)


def check_input(gen, tape):
    require(type(tape) is bytes and len(tape) == 48 and (gen or tape == EMPTY), "跨代输入异常")
    for j in range(0, 48, 4):
        k, addr, new, old = tape[j:j+4]
        require((k == 0 and not (addr or old or new)) or
                (k == 1 and 16 <= addr < 64 and not (old or new)) or
                (k in (2, 3) and addr < 16), "跨代公开动作格式错误")


def audit(seed, gen, tape, rows, observed=True, *, exchange=False, reverse=False):
    key = identity(seed, gen)
    world = seed//4 if exchange else seed
    require(exchange or not reverse, "旧入口不接受规则变化")
    check_input(gen, tape)
    require(48 <= len(rows) <= 96, "寿命越界")
    life, pool, fuel = 48, 0, 768
    hits = [0, 0]
    valid = []
    for t, row in enumerate(rows):
        require(len(row) == 14 and all(type(v) is int and 0 <= v <= 255 for v in row), "格式异常")
        time, who, cost, kind, addr, old, new, dest, gain, rest, bank, pulse, reads, source = row
        require(life and (time, who, dest) == (t, 0, 0) and 1 <= cost <= min(8, fuel), "调度错误")
        require(reads <= cost and (observed or not reads), "计数异常")
        moved = int(t >= 24)
        phase = t-24 if moved else t%12
        base = moved*16
        if not phase:
            cells = bytearray(48)
            initial = identity(world, gen) ^ 0xa5a5a5a5 if moved else world
            cells[base:base+16] = bytes.fromhex(landscape(initial))[:16]
        if t == (0 if exchange else 12):
            pool = 48
        i = base+phase%16
        cells[i] = (cells[i]+1) % 256
        period = 1 if life <= 16 else 4 if life <= 32 else 8
        require(pulse == (life < 48 and t % period == 0), "生命压力错误")
        origin = 0
        if t < 12:
            q = im.draw(key, 3*t, 100)
            if q < 15:
                origin = 1
                a, v = im.draw(key, 3*t+1, 64), im.draw(key, 3*t+2, 256)
                require((kind, addr, new) == (2 if a < 16 else 1, a, v if a < 16 else 0), "探索错误")
            elif q < 75 and tape[4*t] >= 2:
                origin = 2
                require((kind, addr, new) == (2, *tape[4*t+1:4*t+3]), "复制错误")
        require(source == (origin if observed else 0), "动作来源错误")
        ok = False
        reward = 0
        if not kind:
            require(cost == 8 and not (addr or old or new), "空转错误")
        elif kind == 1:
            require(addr < 64 and addr//16 != moved and not (old or new), "拒绝错误")
        else:
            require(kind in (2, 3) and addr//16 == moved and old == cells[addr], "越权或原值错误")
            peer = cells[base+(addr+1)%16]
            ok = new != old and ((new ^ peer) >> 6) == (3 if reverse else 0)
            if ok:
                reward = min((8, 4, 2, 1)[min(hits[moved], 3)], pool, 96-life)
                hits[moved] += int(reward > 0)
            cells[addr] = new
        valid.append(int(ok))
        fuel -= cost
        pool -= reward
        life += reward-1
        require((gain, rest, bank) == (reward, life, pool), "资源账目错误")
    require(not life and len(rows)+pool == 96, "提前终止")
    return fuel, bytes(cells), valid


def trial(image, seed, gen, tape, observed=True):
    identity(seed, gen)
    check_input(gen, tape)
    tail, rows = pr.decode(image, seed, gen, tape, im.HEADER, im.ROW, 0x41524c31, gen, observed)
    require(tuple(tail) == audit(seed, gen, tape, rows, observed)[:2], "公开终态错误")
    return rows


def sample(img, seed):
    records = []
    for arm in range(4):
        parent = None
        for gen in range(GENERATIONS):
            tape = transmit(seed, gen, arm, parent)
            rows = pr.pair(trial, img, 2, seed, gen, tape)
            if not gen and arm:
                require(rows == records[0][-1], "创始代不匹配")
            records.append([arm, gen, rows])
            parent = rows
    return records


if __name__ == "__main__":
    pr.main(TAG, images, sample, SIZE)
