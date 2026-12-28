"""纵向筛选和横向传递。受信任的筛选器只使用已核对的公开记录。"""
import argparse
from dataclasses import dataclass
from random import Random

from audit import require
import imitation as im
import lineage as ln
from isolate import ROOT, build
import protocol as pr

NAMES = ("完全新生", "固定窗口", "等额随机", "只留获奖", "混合纵向",
         "仅换方式", "仅换内容", "同时交换")
CLIMATES = ("稳定", "两代轮换", "第五代突变")
# 两个连续三步片段各演示两次。每组四条谱系初始各有一种排法。
PLANS = ((0, 0, 1, 1), (0, 1, 0, 1), (1, 1, 0, 0), (1, 0, 1, 0))
LANES, GENS = 4, ln.GENERATIONS
FORKS = (2, 5, 6, 7)
SIZE = LANES*(GENS*len(NAMES)+len(FORKS))
TAG = "双向传递"


@dataclass(frozen=True)
class Clip:
    data: bytes
    paid: bool
    born: int
    lane: int


@dataclass(frozen=True)
class Lesson:
    slots: tuple
    plan: int

    def tape(self):
        return b"".join(self.slots[k].data if k < len(self.slots) else bytes(12)
                        for k in PLANS[self.plan])


def regime(seed, gen):
    require(0 <= seed < 2**27 and gen in range(GENS), "群落或世代越界")
    return ((seed//3)%2) ^ (0, gen//2%2, int(gen>=4))[seed%3]


def patterns(seed):
    values = list(range(LANES))
    Random(0x103300000000+seed).shuffle(values)
    return values


def matches(frame, row):
    return (frame[0] >= 2 and row[3] >= 2 and frame[1] == row[4] and frame[2] == row[6])


def review(lesson, rows, *, shift=0):
    """是否重做过一个可见动作，重做时是否真正获补。未重做不能算实际失败。"""
    result = []
    for slot, clip in enumerate(lesson.slots):
        hits = [r for t, r in enumerate(rows[shift:shift+12])
                if PLANS[lesson.plan][t//3] == slot and matches(clip.data[4*(t%3):], r)]
        result.append((bool(hits), any(r[8] for r in hits)))
    return result


def fresh(rows, gen, lane, *, shift=0):
    for start in (12, 15, 18, 21):
        block = rows[shift+start:shift+start+3]
        data = bytes(v for r in block for v in (r[3], r[4], r[6], r[5]))
        yield Clip(data, any(r[8] for r in block), gen, lane)


def choose(seed, gen, lane, policy, lesson, rows, *, shift=0):
    """每名父代有四段新经历和最多两段接收记录。旧奖赏不顺延。"""
    require(shift in (0, 12) and len(rows)>=48 and rows[-1][9]==0
            and lane in range(LANES) and policy in range(8),
            "候选来源错误")
    if policy == 0:
        return ()
    new = list(fresh(rows, gen, lane, shift=shift))
    if policy == 1:
        return tuple(new[:2])
    pool = {}
    for clip, (_, paid) in zip(lesson.slots, review(lesson, rows, shift=shift)):
        pool[clip.data] = Clip(clip.data, paid, clip.born, clip.lane)
    for clip in new:
        if not any(clip.data):
            continue
        # 相同记录只占一格。任何一次当前实得补给就算本代获奖。
        old = pool.get(clip.data)
        if old is None or (clip.paid and not old.paid):
            pool[clip.data] = clip
    options = list(pool.values())
    key = seed*32+gen*4+lane
    Random(0x210000000000+key).shuffle(options)
    coin = Random(0x220000000000+key)
    paid = [x for x in options if x.paid]
    unpaid = [x for x in options if not x.paid and coin.getrandbits(1)]
    picked = (paid + ([] if policy==3 else unpaid))[:2]
    if policy == 2:
        # 容量来自同一父代按混合规则可填的格数，抽取内容时不参考奖赏。
        return tuple(Random(0x230000000000+key).sample(options, len(picked)))
    return tuple(picked)


def route(offer, plans, mode):
    """在同一组内同步交换。只换方式不会携带对方记录，只换内容不会携带对方排法。"""
    require(len(offer)==len(plans)==LANES and mode in range(8), "横向输入错误")
    result = []
    for i, own in enumerate(offer):
        other = offer[(i-1)%LANES]
        plan = plans[(i-1)%LANES] if mode in (5, 7) else plans[i]
        slots = list(own)
        if mode in (6, 7):
            # 最多替换一个获奖状态相同的片段，不加格、不重复凑量。
            replacement = next(((j, x) for j in reversed(range(len(own))) for x in other
                                if x.paid==own[j].paid and all(y.data!=x.data for y in own)), None)
            if replacement is not None:
                j, slots_item = replacement
                slots[j] = slots_item
        result.append(Lesson(tuple(slots), plan))
    return result


def images():
    return [build(exchange=True, observe=v) for v in (True, False)]


def trial(image, seed, gen, lane, tape, observed=True):
    require(lane in range(LANES), "谱系越界")
    reverse = regime(seed, gen)
    key = seed*LANES+lane
    mode = gen+16*reverse
    ln.check_input(gen, tape)
    tail, rows = pr.decode(image, key, mode, tape, im.HEADER, im.ROW, 0x41525831, mode, observed)
    require(tuple(tail) == ln.audit(key, gen, tape, rows, observed,
                                  exchange=True, reverse=reverse)[:2], "终态错误")
    return rows


def walk(seed, evaluate):
    """每代先完成四条独立轨迹，再构造下代输入。末代另取同一批混合父代配对。"""
    plans = patterns(seed)
    founders, fork = {}, {}
    for arm in range(len(NAMES)):
        lessons = [Lesson((), plan) for plan in plans]
        for gen in range(GENS):
            group = []
            for lane, lesson in enumerate(lessons):
                rows = evaluate(arm, gen, lane, lesson, False)
                if gen==0:
                    if not arm:
                        founders[lane] = rows
                    require(rows==founders[lane], "创始代不匹配")
                group.append(rows)
            if gen==GENS-1:
                continue
            offer = [choose(seed, gen, i, arm, lessons[i], group[i]) for i in range(LANES)]
            current = [lesson.plan for lesson in lessons]
            if arm==4 and gen==GENS-2:
                random = [choose(seed, gen, i, 2, lessons[i], group[i]) for i in range(LANES)]
                for mode in FORKS:
                    fork[mode] = route(random if mode==2 else offer, current, mode)
            lessons = route(offer, current, arm)
    for mode in FORKS:
        for lane, lesson in enumerate(fork[mode]):
            evaluate(mode, GENS-1, lane, lesson, True)


def sample(img, seed):
    entries = []

    def evaluate(arm, gen, lane, lesson, fork):
        rows = pr.pair(trial, img, 2, seed, gen, lane, lesson.tape())
        entries.append([arm, gen, lane, int(fork), rows])
        return rows

    walk(seed, evaluate)
    return entries


if __name__ == "__main__":
    p = argparse.ArgumentParser(description=__doc__)
    for key in ("series", "start", "count"):
        p.add_argument("--"+key, type=int, required=True)
    p.add_argument("--workers", type=int, default=1)
    args = p.parse_args()
    require(0 < args.series < 2**32 and 0 <= args.start and args.start+args.count <= 2**27,
            "批次参数错误")
    pr.run(ROOT/"runs"/f"{TAG}-{args.series}", args.start, args.count, images(), sample,
           SIZE, workers=args.workers)
