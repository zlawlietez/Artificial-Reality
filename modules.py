"""匿名模块实验。只处理公开行为、主动展示、可关闭的匿名调用与端口次数。"""
from dataclasses import dataclass
from struct import Struct

from audit import require
import exchange as ex
from isolate import build
import lineage as ln
import protocol as pr
from reception import run_batch
from study import landscape

TAG = "模块调用"
NAMES = ("平坦存储", "按址调用", "自主匹配", "自主时随机", "强制匹配", "强制随机", "只扣预算",
         "独立期清空", "独立期禁调", "关闭合并", "换址强制匹配", "换址强制随机", "换址只扣预算")
(FLAT, DIRECT, FREE, RANDOM, FIRST, FIRST_RAND, CHARGE, RESET, CLOSED, NO_MERGE,
 LATE, LATE_RAND, LATE_CHARGE) = range(len(NAMES))
HEADER, ROW = Struct("<6I48s"), Struct("<24B")
STAMP, PROBE = 0x41524d39, 0x41525039
ANON = tuple(range(1, 9))
SYMBOLS = {0, *ANON, *(n+16 for n in ANON)}
EMPTY = bytes(12)
SIZE = len(NAMES)


@dataclass(frozen=True)
class Lesson:
    content: bytes = ln.EMPTY
    up: bytes = EMPTY
    across: bytes = EMPTY

    def tape(self, gen):
        ln.check_input(gen, self.content)
        require(gen or self.up==EMPTY, "创始代没有纵向来源")
        for channel in (self.up, self.across):
            require(type(channel) is bytes and len(channel)==12 and set(channel)<=SYMBOLS,
                    "展示格式错误")
        return self.content+self.up+self.across


def images(probe=False):
    return [build(modules=not probe, probe=probe, observe=v) for v in (True, False)]


def audit(seed, gen, lane, kind, rows, observed=True):
    reverse = ex.regime(seed, gen)
    require(lane in range(4) and kind in range(SIZE), "条件错误")
    require(48 <= len(rows) <= 96, "寿命越界")
    valid = []
    life, pool, fuel = 48, 48, 768
    grants = [0, 0]
    for t, r in enumerate(rows):
        require(len(r)==24 and all(type(x) is int and 0<=x<256 for x in r), "报告字段不符")
        tick, who, cost, action, addr, before, after, dest, gain, rest, bank, pulse = r[:12]
        show, up, across, content = r[12:16]
        require(life and (tick, who, dest)==(t, 0, 0) and 1<=cost<=min(8, fuel), "调度错误")
        require(observed or not any(r[13:]), "关闭观测仍有记录")
        calls = [v for v in r[16:] if v]
        require(all(v in ANON for v in calls) and r[16:16+len(calls)]==calls, "匿名编号错误")
        require(up+across+content+len(calls)+int(action!=0) <= cost, "端口调用超支")
        require(12<=t<24 or not (up or across or content), "撤示后端口泄漏")
        if t in (0, 24):
            issued = 0
        if show:
            require((t<12 or 24<=t<36) and show in SYMBOLS and (calls or not observed),
                    "违规展示")
            require((show&15)<=issued+1 and not (kind==DIRECT and show>16), "展示编号异常")
            issued = max(issued, show&15)
        if kind==FLAT or (kind==CLOSED and t>=24):
            require(not calls and not show, "关闭时仍能调用")
        moved = int(t>=36)
        base = 16*moved
        phase = t-36 if moved else t%12
        if not phase:
            initial = ln.identity(seed, gen)^0xa5a5a5a5 if moved else seed
            cells = bytearray(48)
            cells[base:base+16] = bytes.fromhex(landscape(initial))[:16]
        i = base+phase%16
        cells[i] = (cells[i]+1)%256
        period = 1 if life<=16 else 4 if life<=32 else 8
        require(pulse==(life<48 and not t%period), "压力核对失败")
        ok, reward = False, 0
        if not action:
            require(cost==8 and not (addr or before or after), "空转错误")
        elif action==1:
            require(addr<64 and addr//16!=moved and not (before or after), "拒绝错误")
        else:
            require(action in (2,3) and addr//16==moved and before==cells[addr], "改写权限或原值错误")
            peer = cells[base+(addr+1)%16]
            ok = after!=before and ((after^peer)>>6)==(3 if reverse else 0)
            if ok:
                reward = min(8>>min(3, grants[moved]), pool, 96-life)
                grants[moved] += int(reward>0)
            cells[addr] = after
        valid.append(int(ok))
        fuel -= cost
        pool -= reward
        life += reward-1
        require((gain, rest, bank)==(reward, life, pool), "公开账目错误")
    require(not life and len(rows)+pool==96, "非自然终止")
    return fuel, bytes(cells), valid


def trial(image, seed, gen, lane, kind, lesson, probe=False, observed=True):
    require(lane in range(4) and kind in range(SIZE), "实验编号错误")
    mode = gen+16*ex.regime(seed, gen)
    end, rows = pr.decode(image, seed*4+lane, mode, lesson.tape(gen)+bytes([kind]),
                          HEADER, ROW, PROBE if probe else STAMP, mode+32*kind, observed)
    require(tuple(end)==audit(seed, gen, lane, kind, rows, observed)[:2], "公开终态不符")
    return rows


def local_lane(seed):
    return seed//6%4


def check_local(traces):
    for kind, t in ((RESET, 24), (CLOSED, 24), (LATE, 36), (LATE_RAND, 36), (LATE_CHARGE, 36),
                    (FIRST, 12), (FIRST_RAND, 12), (CHARGE, 12)):
        require(traces[kind][:t]==traces[FREE][:t], "干预前轨迹不一致")


def sample(img, seed):
    traces = [pr.pair(trial, img, 11, seed, 0, local_lane(seed), k, Lesson()) for k in range(SIZE)]
    check_local(traces)
    return [[i, r] for i, r in enumerate(traces)]


if __name__=="__main__":
    run_batch(TAG, SIZE, images, sample)
