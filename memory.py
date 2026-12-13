"""自主经验与重置拆分。实验体仅由硬件来宾执行，主机只安排条件与核算账目。"""
import argparse
from contextlib import closing
from hashlib import sha256
import json

from audit import require
from capsule import advance
from isolate import ROOT
from public import MEMORY
from study import Study, landscape, verify


def draw(label, seed, stage):
    data = f"memory-1/{label}/{seed}/{stage}".encode()
    return int.from_bytes(sha256(data).digest()[:4], "little")


def balanced(seed, stage, first):
    # 每个连续八种子区块内，无放回打乱全部八个时相，配对组共用。
    block = first + 8*((seed-first)//8)
    return sorted(range(8), key=lambda i: draw(f"phase-{i}", block, stage))[seed-block]


def novel(seed):
    # 库与位置轮换，最高两位使用同一双射，低六位换为新数据。保持邻接关系。
    prior = bytes.fromhex(landscape(seed))
    low = bytes.fromhex(landscape(draw("novel", seed, 1)))
    result = bytearray()
    for i in range(48):
        bank, offset = divmod(i, 16)
        original = prior[((bank+1) % 3)*16 + (offset+5) % 16]
        result.append(((original ^ 192) & 192) | (low[i] & 63))
    return result.hex()


def condition(seed, arm, tick, first):
    """返回个体种子、时相偏移、判据、密封条件、是否出生、下一边界与新库值。"""
    if arm < 8:
        stage = min(tick//12, 3)
        policy = 4 if arm in (1, 5, 7) else 5 if arm == 3 else 3
        reverse = stage >= 2 and arm not in (4, 5) and (stage == 2 or arm in (6, 7))
        shift = (3 - 12*stage) % 8 if stage else 0
        switch = tick in (12, 24, 36)
        return (seed, shift, 2 if reverse else 1, policy, tick == 0 or (arm == 2 and switch),
                12*(stage+1) if stage < 3 else 256, novel(seed) if switch else None)
    stage = min(tick//16, 2)
    balanced_phase = arm in (10, 11, 13)
    shift = (3 if stage else 0) + (balanced(seed, stage, first) if balanced_phase else 0)
    origin = draw("birth", seed, stage) if stage and arm in (9, 11) else seed
    return (origin, shift % 8, 2 if stage == 2 else 1, 6,
            tick == 0 or (arm < 12 and tick in (16, 32)),
            16*(stage+1) if stage < 2 else 256,
            landscape(seed ^ 0xa5a5a5a5) if tick == 16 else None)


class Memory(Study):
    version, arms, prefix = 3, MEMORY, "经验-"

    def __init__(self, root, series, start, count, chunk, observe):
        require(count in range(8, 129, 8) and 0 <= start <= 2**32-count, "需要完整八时相区块")
        require(1 <= series < 2**32 and 1 <= chunk <= 256, "编号或分段越界")
        seeds = range(start, start+count)
        fresh = {draw("birth", s, k) for s in seeds for k in (1, 2)}
        require(len(fresh) == count*2 and fresh.isdisjoint(seeds), "新生种子冲突")
        super().__init__(root, series, start, count, chunk, observe)

    def expected(self, arm, until):
        return True

    def tape(self, key):
        return {}

    def step(self, key, limit, tape):
        seed, g, arm = key
        prior, packet = self.state(key)
        tick, life, _, fuel, _, _ = prior
        if tick >= limit or not any(life) or not fuel:
            return False
        origin, shift, rule, policy, fresh, boundary, cells = condition(seed, arm, tick, self.seeds.start)
        start = prior[:]
        if cells is not None:
            start[5] = cells
        if tick and fresh:
            require(packet is not None and all(life), "新生边界异常")
            self.db.execute("INSERT INTO paused VALUES(?,?,?,?,?,?)",
                            (*key, tick, json.dumps(prior), packet))
            packet = None
        cut = min(limit, tick+self.chunk, boundary)
        segment = (start, shift, rule, policy, tape, self.observed)
        binding = [self.config, seed, g, arm, origin, policy]
        after, rows, sealed = advance(self.image, origin, (1, 3, 11)[g], cut,
                                      binding, prior, packet, segment, fresh)
        part = [3, self.series, seed, g, arm, origin, shift, rule, int(fresh), start, rows, after]
        self.save(key, after, sealed, part)
        self.steps += len(rows)
        self.partitions += 1
        return True


def main():
    parser = argparse.ArgumentParser(description=__doc__)
    parser.add_argument("--series", type=int, default=1)
    parser.add_argument("--start", type=int, default=0)
    parser.add_argument("--count", type=int, default=8)
    parser.add_argument("--chunk", type=int, default=256, help="阶段内的分段上限")
    parser.add_argument("--until", type=int, default=256)
    parser.add_argument("--delay", type=int, default=0)
    parser.add_argument("--verify", action="store_true")
    args = parser.parse_args()
    if not 1 <= args.until <= 256 or not 0 <= args.delay <= 10000:
        parser.error("暂停时刻或间隔越界")
    params = ROOT, args.series, args.start, args.count, args.chunk
    with closing(Memory(*params, True)) as on:
        results = {"开启": on.run(args.until, args.delay)}
        if args.verify:
            with closing(Memory(*params, False)) as off:
                results["关闭"] = off.run(args.until, args.delay)
                results["核验"] = verify(off, on, args.until)
        print(json.dumps(results, ensure_ascii=False, indent=2), flush=True)
        print(on.log)


if __name__ == "__main__":
    main()
