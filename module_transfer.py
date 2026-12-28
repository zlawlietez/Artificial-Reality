"""匿名方法的纵向传递和同代横向传递。只取主动展示和公开外部事件。"""
from random import Random

from audit import require
import exchange as ex
import modules as mo
import protocol as pr
from reception import run_batch

TAG = "方法传递"
NAMES = ("无传递", "纵向方法", "横向方法", "两向方法", "只传行为", "行为及两向方法",
         "同父仅纵向", "纵向乱序", "横向乱序", "两向换名", "不显调用类别", "同父只传行为")
MAIN = tuple(range(6))
FORKS = tuple(range(6,12))
SIZE = ex.LANES*(ex.GENS*len(MAIN)+(ex.GENS-1)*len(FORKS))


def offer(rows, start):
    """仅访问独立的展示字段。与接收者共享的窗口内重新编号。"""
    require(start in (0,24) and len(rows)>=48 and rows[-1][9]==0, "展示源未结束")
    channel = bytes(r[12] for r in rows[start:start+12])
    require(set(channel)<=mo.SYMBOLS, "展示越界")
    return channel


def shuffle(seq, key):
    seq = list(seq)
    Random(0x390000000000+key).shuffle(seq)
    return bytes(seq)


def rename(seq, key):
    # 置换无固定点，保留空位、类别、顺序与重复关系。互不通用的名字没有寻址权。
    order = list(mo.ANON)
    rng = Random(0x590000000000+key)
    for j in range(7,0,-1):
        k = rng.randrange(j)
        order[j], order[k] = order[k], order[j]
    return bytes((v&16)+order[(v&15)-1] if v else 0 for v in seq)


def strip(seq):
    return bytes(v&15 for v in seq)


def fork_inputs(both, mixed, key):
    up, across = both.up, both.across
    return (mo.Lesson(up=up),
            mo.Lesson(up=shuffle(up,2*key), across=across),
            mo.Lesson(up=up, across=shuffle(across,2*key+1)),
            mo.Lesson(up=rename(up,2*key), across=rename(across,2*key+1)),
            mo.Lesson(up=strip(up), across=strip(across)),
            mo.Lesson(content=mixed.content))


def walk(seed, evaluate):
    # 每代先在完全无输入的四条轨迹上收齐交流前的公开展示。其余分区必须逐步复现
    # 完整的前十二步。没有任何晚于这个边界的同代信息能进入接收通道。
    plans = ex.patterns(seed)
    prior = {k:[mo.EMPTY]*4 for k in (1,3,5)}
    contents = {k:[ex.Lesson((),p) for p in plans] for k in (4,5)}
    for gen in range(ex.GENS):
        founding = [evaluate(gen,i,0,mo.Lesson()) for i in range(4)]
        peers = [offer(founding[(i-1)%4],0) for i in range(4)]
        for i,base in enumerate(founding):
            across = peers[i]
            lessons = [mo.Lesson(), mo.Lesson(up=prior[1][i]), mo.Lesson(across=across),
                       mo.Lesson(up=prior[3][i],across=across),
                       mo.Lesson(content=contents[4][i].tape()),
                       mo.Lesson(contents[5][i].tape(),prior[5][i],across)]
            if gen:
                lessons.extend(fork_inputs(lessons[3], lessons[5], (seed*8+gen)*4+i))
                require(lessons[6].up==lessons[3].up and lessons[2].across==lessons[3].across,
                        "同源分支错位")
            seen = {lessons[0]:base}
            for a in range(1,len(lessons)):
                lesson = lessons[a]
                rows = evaluate(gen,i,a,lesson)
                require(rows[:12]==base[:12], "同代交流前历史改变")
                if lesson in seen:
                    require(rows==seen[lesson], "同条件同输入输出不同")
                seen[lesson] = rows
                if gen==7:
                    continue
                if a in prior:
                    prior[a][i] = offer(rows,24)
                if a in contents:
                    slots = ex.choose(seed, gen, i, 4, contents[a][i], rows, shift=12)
                    contents[a][i] = ex.Lesson(slots, plans[i])


def sample(img, seed):
    entries = []
    def evaluate(gen, lane, arm, lesson):
        rows = pr.pair(mo.trial, img, 11, seed, gen, lane, mo.FREE, lesson)
        entries.append([gen,lane,arm,rows])
        return rows
    walk(seed, evaluate)
    require(len(entries)==SIZE, "分支数不符")
    return entries


if __name__=="__main__":
    run_batch(TAG, SIZE, mo.images, sample)
