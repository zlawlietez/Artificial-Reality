"""保持上轮实验体不变，独立切换示范的可读性和直接代做。"""
import argparse

from audit import require
import exchange as ex
import imitation as im
from isolate import ROOT, build
import lineage as ln
import protocol as pr

TAG = "读取与代做"
NAMES = ("两者关闭", "只读示范", "只由程序代做", "读取并代做")
SIZE = ex.LANES*(ex.GENS*4 + (ex.GENS-1)*3)


def images():
    return [build(reception=True, observe=o) for o in (True, False)]


def audit(seed, gen, lane, access, tape, rows, observed=True):
    require(access in range(4) and lane in range(4), "接收条件越界")
    ln.check_input(gen, tape)
    # 原核算器仅在核对外部替换动作时使用示范。读取端能否看到它由另一个开关控制。
    used = tape if access & 2 else ln.EMPTY
    return ln.audit(seed*4+lane, gen, used, rows, observed, exchange=True,
                    reverse=ex.regime(seed, gen))


def trial(image, seed, gen, lane, access, tape, observed=True):
    require(access in range(4) and lane in range(4), "接收条件越界")
    ln.check_input(gen, tape)
    mode = gen+16*ex.regime(seed, gen)
    end, rows = pr.decode(image, seed*4+lane, mode, tape+bytes([access]), im.HEADER, im.ROW,
                          0x41525231, mode+32*access, observed)
    require(tuple(end)==audit(seed, gen, lane, access, tape, rows, observed)[:2], "接收终态不符")
    return rows


def walk(seed, evaluate):
    # 每一组各自传八代。再把全开组每一代的同一份示范交给另外三种接收者，分支不繁衍。
    for lane, plan in enumerate(ex.patterns(seed)):
        lessons = [ex.Lesson((), plan) for _ in NAMES]
        for gen in range(ex.GENS):
            group = [evaluate(gen, lane, a, lessons[a], False) for a in range(4)]
            if not gen:
                require(group.count(group[0])==4, "创始代不匹配")
            else:
                for a in range(3):
                    rows = evaluate(gen, lane, a, lessons[3], True)
                    if not a or lessons[3].tape()==lessons[a].tape():
                        require(rows==group[a], "不可见的输入改变了行为")
            if gen+1<ex.GENS:
                lessons = [ex.Lesson(ex.choose(seed, gen, lane, 4, lessons[a], rows), plan)
                           for a, rows in enumerate(group)]


def sample(img, seed):
    entries = []

    def evaluate(gen, lane, a, lesson, fork):
        rows = pr.pair(trial, img, 2, seed, gen, lane, a, lesson.tape())
        entries.append([gen, lane, a, int(fork), rows])
        return rows
    walk(seed, evaluate)
    return entries


def run_batch(tag, size, maker, sampler):
    p = argparse.ArgumentParser(description=tag)
    for key in ("series", "start", "count"):
        p.add_argument("--"+key, type=int, required=True)
    p.add_argument("--workers", type=int, default=1)
    a = p.parse_args()
    require(0 < a.series < 2**32 and 0 <= a.start < a.start+a.count <= 2**27,
            "批次参数不符")
    pr.run(ROOT/"runs"/f"{tag}-{a.series}", a.start, a.count, maker(), sampler, size,
           workers=a.workers)


if __name__ == "__main__":
    run_batch(TAG, SIZE, images, sample)
