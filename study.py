"""对照实验。只调用硬件分区，公开订阅者没有任何控制入口。"""
import argparse
from concurrent.futures import ThreadPoolExecutor
from contextlib import closing
from hashlib import sha256
import json
import sqlite3
import time

from audit import require
from capsule import advance
from isolate import build, ROOT
from public import ARMS, GROUPS, encode

SCHEMA = """
CREATE TABLE IF NOT EXISTS config (id INTEGER PRIMARY KEY, value TEXT);
CREATE TABLE IF NOT EXISTS active (
 seed INTEGER, g INTEGER, arm INTEGER, ledger TEXT, packet BLOB, PRIMARY KEY(seed,g,arm));
CREATE TABLE IF NOT EXISTS paused (
 seed INTEGER, g INTEGER, arm INTEGER, tick INTEGER, ledger TEXT, packet BLOB,
 PRIMARY KEY(seed,g,arm,tick));
CREATE TABLE IF NOT EXISTS parts (
 seq INTEGER PRIMARY KEY, seed INTEGER, g INTEGER, arm INTEGER, tick INTEGER, data BLOB,
 UNIQUE(seed,g,arm,tick));
"""


def landscape(seed):
    # 仅生成公共资料库。任何个体字节均由来宾初始化。
    cells = bytearray()
    for _ in range(48):
        seed = (1664525*seed + 1013904223) % 2**32
        cells.append(seed >> 24)
    return cells.hex()


def initial(seed, g):
    n = 3 if g else 1
    return [0, [48]*n, 48*n, 768*n, [[0]*3 for _ in range(n)], landscape(seed)]


def track(db, key):
    for data, in db.execute("SELECT data FROM parts WHERE seed=? AND g=? AND arm=? ORDER BY tick", key):
        yield json.loads(data)


def compare(left, right):
    # 读计数是唯一在关闭观测时不产生的量。其他每个字段、每个时间片均须相同。
    require(len(left) == len(right), "观测配对缺失")
    for a, b in zip(left, right):
        require(a[:10] == b[:10] and a[11] == b[11], "观测改变环境或资源")
        require(len(a[10]) == len(b[10]), "观测改变调度")
        for x, y in zip(a[10], b[10]):
            require(not any(x[12:16]) and x[:12]+x[16:] == y[:12]+y[16:], "观测改变事件")


class Study:
    version, arms, prefix = 2, ARMS, ""

    def expected(self, arm, until):
        return arm not in (1, 2) or until >= (16 if arm == 1 else 32)

    def __init__(self, root, series, start, count, chunk, observe):
        self.observed = observe
        self.image = build(continuity=True, observe=observe, experience=self.version == 3)
        self.seeds = range(start, start+count)
        self.chunk, self.series = chunk, series
        self.config = [self.version, series, start, count, chunk, int(observe), sha256(self.image).hexdigest()]
        vault = root / "vault"
        vault.mkdir(exist_ok=True)
        location = vault / f"{self.prefix}{series}-{int(observe)}.sqlite"
        self.db = sqlite3.connect(location, isolation_level=None)
        self.db.execute("PRAGMA secure_delete=ON")
        self.db.executescript(SCHEMA)
        self.db.execute("INSERT OR IGNORE INTO config VALUES(1,?)", (json.dumps(self.config),))
        saved = self.db.execute("SELECT value FROM config WHERE id=1").fetchone()[0]
        if self.config != json.loads(saved):
            self.db.close()
            raise ValueError("实验编号已使用，配置或来宾映像不同，拒绝混用")
        self.output = root / "runs" / f"{self.prefix}{series}"
        self.log = self.output / "外部事件.jsonl"
        self.publications = []
        self.steps = 0
        self.partitions = 0

    def close(self):
        self.db.close()

    def source(self, seed, arm):
        if arm not in (4, 5):
            return seed
        return self.seeds[(seed-self.seeds.start+1) % len(self.seeds)]

    def tape(self, key):
        seed, g, arm = key
        if arm not in (4, 5):
            return {}
        donor = (self.source(seed, arm), g, 0)
        return {(r[0], r[1]): r for p in track(self.db, donor) for r in p[10]}

    def state(self, key):
        row = self.db.execute("SELECT ledger,packet FROM active WHERE seed=? AND g=? AND arm=?", key).fetchone()
        if row:
            ledger, sealed = json.loads(row[0]), row[1]
            require(bool(any(ledger[1])) == (sealed is not None), "生存记录与密封件不符")
            return ledger, sealed
        seed, g, arm = key
        require(self.version == 3 or arm not in (1, 2), "未到预定分支点")
        world = self.source(seed, arm) if self.version == 2 and arm == 5 else seed
        return initial(world, g), None

    def save(self, key, ledger, packet, part):
        self.db.execute("INSERT OR REPLACE INTO active VALUES(?,?,?,?,?)",
                        (*key, json.dumps(ledger), packet))
        self.db.execute("INSERT INTO parts(seed,g,arm,tick,data) VALUES(?,?,?,?,?)",
                        (*key, ledger[0], encode(part)))

    def fork(self, key, after, packet):
        # 只能在源分支首次到达规定边界的同一事务中发生。死亡后无分支接口。
        seed, g, arm = key
        if arm or after[0] not in (16, 32):
            return
        target = 1 if after[0] == 16 else 2
        require(packet is not None and all(after[1]), "分支时个体已结束")
        self.db.execute("INSERT INTO active VALUES(?,?,?,?,?)",
                        (seed, g, target, json.dumps(after), packet))
        for p in list(track(self.db, key)):
            p[4] = target
            self.db.execute("INSERT INTO parts(seed,g,arm,tick,data) VALUES(?,?,?,?,?)",
                            (seed, g, target, p[11][0], encode(p)))

    def step(self, key, limit, tape):
        seed, g, arm = key
        prior, sealed = self.state(key)
        t, life, _, fuel, _, _ = prior
        if t >= limit or not any(life) or not fuel:
            return False
        cut = min(t+self.chunk, limit, 16 if t < 16 else 32 if t < 32 else 256)
        source = self.source(seed, arm)
        if arm in (4, 5):
            require(tape and max(x[0] for x in tape) >= min(47, cut-1), "供体尚未完成")
        migrated = arm != 1 and t >= 16
        shift = 3 if migrated else 0
        rule = 2 if t >= 32 and arm not in (1, 2) else 1
        start = prior[:]
        if migrated and t == 16:
            start[5] = landscape((source if arm == 5 else seed) ^ 0xa5a5a5a5)
        if arm == 3 and t in (16, 32):
            # 新生的是身份，继续消耗的是匹配的外部槽位预算。原个体暂停留存。
            self.db.execute("INSERT INTO paused VALUES(?,?,?,?,?,?)",
                            (*key, t, json.dumps(prior), sealed))
            sealed = None
        fresh = t == 0 or (arm == 3 and t in (16, 32))
        mode = (0, 2, 10)[g] | int(arm != 6)
        control = {4: 1, 5: 2}.get(arm, 0)
        segment = (start, shift, rule, control, tape, self.observed)
        binding = [self.config, seed, g]
        after, rows, packet = advance(self.image, seed, mode, cut, binding, prior, sealed, segment, fresh)
        part = [2, self.series, seed, g, arm, source, shift, rule, int(fresh), start, rows, after]
        self.save(key, after, packet, part)
        self.fork(key, after, packet)
        self.steps += len(rows)
        self.partitions += 1
        return True

    def _publish(self, pool, stream, cursor):
        records = self.db.execute("SELECT seq,data FROM parts WHERE seq>? ORDER BY seq", (cursor,))
        chunks = []
        for cursor, data in records:
            chunks.append(data)
        if chunks:
            self.publications.append(pool.submit(stream.write, b"".join(chunks)))
        return cursor

    def run(self, until=256, delay=0):
        self.publications.clear()
        self.steps = self.partitions = 0
        start, cpu = time.perf_counter(), time.process_time()
        with ThreadPoolExecutor(max_workers=1) as pool:
            # 发布是事务提交后的单向副本。续跑时原子重建已有前缀，从不读回日志。
            stream = None
            try:
                if self.observed:
                    self.output.mkdir(parents=True, exist_ok=True)
                    tmp = self.output / "事件前缀.tmp"
                    cursor = 0
                    with tmp.open("wb") as dest:
                        for cursor, data in self.db.execute("SELECT seq,data FROM parts ORDER BY seq"):
                            dest.write(data)
                    tmp.replace(self.log)
                    stream = self.log.open("ab", buffering=0)
                for arm in range(len(self.arms)):
                    if not self.expected(arm, until):
                        continue
                    for g in range(len(GROUPS)):
                        for seed in self.seeds:
                            key = seed, g, arm
                            tape = self.tape(key)
                            while True:
                                self.db.execute("BEGIN IMMEDIATE")
                                try:
                                    ran = self.step(key, until, tape)
                                    self.db.commit()
                                except BaseException:
                                    self.db.rollback()
                                    raise
                                if not ran:
                                    break
                                if stream:
                                    cursor = self._publish(pool, stream, cursor)
                                if delay:
                                    time.sleep(delay/1000)
                size = sum(task.result() for task in self.publications)
            finally:
                pool.shutdown(wait=True)
                if stream:
                    stream.close()
        return dict(分区=self.partitions, 时间片=self.steps, 秒=round(time.perf_counter()-start, 4),
                    进程处理器秒=round(time.process_time()-cpu, 4), 追加字节=size, 映像=self.config[-1])


def verify(a, b, until=256):
    require(a.config[:5] == b.config[:5] and not a.observed and b.observed, "对照配置不匹配")
    runs = events = 0
    for g in range(3):
        for seed in a.seeds:
            for arm in range(len(a.arms)):
                key = seed, g, arm
                first, second = list(track(a.db, key)), list(track(b.db, key))
                expected = a.expected(arm, until)
                if expected:
                    require(first and second, "应有的轨迹缺失")
                    end = first[-1][11]
                    require(end[0] >= until or not any(end[1]) or not end[3], "轨迹不完整")
                compare(first, second)
                runs += bool(first)
                events += sum(len(p[10]) for p in first)
    return dict(轨迹对=runs, 逐条事件对=events, 不一致=0)


def main():
    parser = argparse.ArgumentParser(description=__doc__)
    parser.add_argument("--series", type=int, default=1, help="实验编号，相同配置再次启动即接续")
    parser.add_argument("--start", type=int, default=0)
    parser.add_argument("--count", type=int, default=4)
    parser.add_argument("--chunk", type=int, default=16, help="每次分区最多运行的周期数")
    parser.add_argument("--until", type=int, default=256, help="本次运行的暂停边界")
    parser.add_argument("--delay", type=int, default=0, help="分区之间的展示间隔，毫秒")
    parser.add_argument("--verify", action="store_true", help="追加不开观测的独立配对试验")
    a = parser.parse_args()
    if not (1 <= a.series < 2**32 and 2 <= a.count <= 128 and 0 <= a.start <= 2**32-a.count
            and 1 <= a.chunk <= 256 and 1 <= a.until <= 256 and 0 <= a.delay <= 10000):
        parser.error("实验编号、种子数、分段长度、暂停时刻或间隔越界")
    args = ROOT, a.series, a.start, a.count, a.chunk
    with closing(Study(*args, True)) as on:
        summary = {"开启": on.run(a.until, a.delay)}
        if a.verify:
            with closing(Study(*args, False)) as off:
                summary["关闭"] = off.run(a.until, a.delay)
                summary["核验"] = verify(off, on, a.until)
        print(json.dumps(summary, ensure_ascii=False, indent=2))
        print(on.log)


if __name__ == "__main__":
    main()
