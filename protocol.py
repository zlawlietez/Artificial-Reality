"""独立实验共用的公开输入、配对、批次与完整性检查。"""
import argparse
import ctypes as c
from concurrent.futures import ProcessPoolExecutor
from hashlib import sha256
import json

from audit import require
from isolate import ROOT, isolated


class Stimulus:
    def __init__(self, data):
        require(type(data) is bytes and 0 < len(data) <= 4096, "输入越界")
        self.data = data

    def prepare(self, private, public):
        c.memmove(public, self.data, len(self.data))

    def finish(self, private, report):
        pass


def decode(image, seed, mode, data, header, event, stamp, code, observed, minimum=48):
    raw = isolated(image, seed, mode, 96, transfer=Stimulus(data))
    require(len(raw) == 65536, "报告长度异常")
    tag, key, config, flag, count, *tail = header.unpack_from(raw)
    require((tag, key, config, flag) == (stamp, seed, code, int(observed)), "入口或配置错误")
    end = header.size + count*event.size
    require(minimum <= count <= 96 and not any(raw[end:]), "轨迹越界或尾部非零")
    return tail, [list(r) for r in event.iter_unpack(raw[header.size:end])]


def pair(trial, images, fields, *args):
    on = trial(images[0], *args, observed=True)
    off = trial(images[1], *args, observed=False)
    require([r[:-fields]+[0]*fields for r in on] == off, "观测改变了公开事件")
    return on


def samples(start, count, images, sample, workers):
    if workers == 1:
        for seed in range(start, start+count):
            yield seed, sample(images, seed)
        return
    # 每个进程只串行管理自己的虚拟分区，不在线程之间共享宿主映射。
    with ProcessPoolExecutor(max_workers=workers) as pool:
        for block in range(start, start+count, workers):
            jobs = [(s, pool.submit(sample, images, s))
                    for s in range(block, min(start+count, block+workers))]
            for seed, job in jobs:
                yield seed, job.result()


def run(folder, start, count, images, sample, size, *, extra=0, workers=1):
    require(0 < count <= 4096 and 0 <= start <= 2**32-count, "种子范围不符")
    require(1 <= workers <= 4, "并行度不符")
    folder.mkdir(parents=True, exist_ok=False)
    digest = sha256()
    temp = folder/"核对中.jsonl"
    total = 0
    with temp.open("xb") as log:
        for i, (seed, rows) in enumerate(samples(start, count, images, sample, workers), 1):
            require(len(rows) == size, "缺少配对条件")
            total += sum(len(x[-1]) for x in rows)
            line = json.dumps([seed, rows], separators=(",", ":")).encode("ascii")+b"\n"
            log.write(line)
            digest.update(line)
            if not i % (8 if size>100 else 32):
                print(folder.name, i, "/", count, flush=True)
    temp.rename(folder/"外部事件.jsonl")
    info = dict(起始种子=start, 种子数=count, 配对轨迹=count*size, 配对周期=total,
                另行复跑=count*extra, 事件摘要=digest.hexdigest(),
                映像摘要=[sha256(img).hexdigest() for img in images])
    (folder/"核对记录.json").write_text(json.dumps(info, ensure_ascii=False, indent=2), encoding="utf8")
    print(folder.name, info["配对轨迹"], total, info["事件摘要"])


def read(folder, size, *, extra=0):
    info = json.loads((folder/"核对记录.json").read_text(encoding="utf8"))
    first, count = info["起始种子"], info["种子数"]
    require(0 < count <= 4096 and 0 <= first <= 2**32-count, "样本范围错误")
    digest = sha256()
    ticks = 0
    with (folder/"外部事件.jsonl").open("rb") as f:
        for seed in range(first, first+count):
            line = f.readline(max(524288, size*8192))
            require(line.endswith(b"\n"), "记录截断")
            digest.update(line)
            key, entries = json.loads(line)
            require(key == seed and len(entries) == size, "种子或对照组缺失")
            ticks += sum(len(entry[-1]) for entry in entries)
            yield seed, entries
        require(not f.read(1) and digest.hexdigest() == info["事件摘要"], "摘要不符")
    require((count*size, ticks, count*extra) ==
            (info["配对轨迹"], info["配对周期"], info["另行复跑"]), "配对数量不符")


def main(tag, images, sample, size, *, extra=0):
    p = argparse.ArgumentParser(description=tag)
    p.add_argument("--series", type=int, required=True)
    p.add_argument("--start", type=int, required=True)
    p.add_argument("--count", type=int, default=8)
    args = p.parse_args()
    require(1 <= args.series < 2**32, "实验编号越界")
    run(ROOT/"runs"/f"{tag}-{args.series}", args.start, args.count, images(), sample, size, extra=extra)
