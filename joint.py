"""在完全相同的题目历史之后，分别运行四种末题。单边信息的平衡正确率上限为一半。"""
from random import Random
from struct import Struct

from audit import require
from isolate import build
import protocol as pr

TAG = "信息整合"
NAMES = ("断开", "真实传信", "自身回传", "无关输入传信")
SIZE = 4*len(NAMES)
HEADER, ROW = Struct("<6I"), Struct("<7B")
PROBE = 23


def images():
    return [build(joint=True, observe=v) for v in (True, False)]


def questions(seed, probe):
    require(0 <= seed < 2**32 and probe in range(4), "输入参数异常")
    rng = Random(0x317450ba00000000+seed)
    tape = bytearray(rng.getrandbits(3) for _ in range(48))
    tape[PROBE] = (tape[PROBE] & 4) | probe
    return bytes(tape)


def target(q):
    return (q & 1) ^ ((q >> 1) & 1)


def audit(seed, probe, rows, observed=True):
    tape = questions(seed, probe)
    require(48 <= len(rows) <= 96, "寿命越界")
    life, pool, fuel = 48, 48, 1536
    for t, row in enumerate(rows):
        require(len(row)==7 and all(type(x) is int and 0 <= x <= 255 for x in row), "记录异常")
        cost, answer, gain, rest, bank, pulse, reads = row
        require(life and 2 <= cost <= min(16, fuel) and reads <= cost and (observed or not reads),
                "调度错误")
        require(answer in (0, 1, 2) and (t%2 or not answer), "提前作答")
        period = 1 if life <= 16 else 4 if life <= 32 else 8
        require(pulse == (life < 48 and t % period == 0), "生存压力异常")
        correct = int(answer-1 == target(tape[t//2]))
        require(gain == min(correct, pool), "非正确作答获得补给或奖励遗漏")
        life += gain-1
        pool -= gain
        fuel -= cost
        require((rest, bank) == (life, pool), "资源账目错误")
    require(not life and len(rows)+pool == 96, "提前终止")
    return fuel


def trial(image, seed, mode, probe, observed=True):
    require(mode in range(4), "未知连线")
    tail, rows = pr.decode(image, seed, mode, questions(seed, probe), HEADER, ROW,
                           0x41524a31, mode, observed)
    require([audit(seed, probe, rows, observed)] == tail, "总预算错误")
    return rows


def paired(mode, arms):
    require(len(arms) == 4 and all(len(a) >= 48 for a in arms), "末题缺失")
    end = PROBE*2
    require(all(a[:end] == arms[0][:end] for a in arms), "末题前的历史有差异")
    if mode != 1:
        for j in (0, 2):
            require(arms[j][end+1][1] == arms[j+1][end+1][1], "对照组泄露了对方信息")


def sample(img, seed):
    entries = []
    for mode in range(4):
        arms = [pr.pair(trial, img, 1, seed, mode, i) for i in range(4)]
        paired(mode, arms)
        entries.extend([mode, i, rows] for i, rows in enumerate(arms))
    return entries


if __name__ == "__main__":
    pr.main(TAG, images, sample, SIZE)
