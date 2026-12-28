"""新种子复核。由个体决定何时提出请求的各组，仅改变候选选择规则。"""
from audit import require
import exchange as ex
from isolate import build
import modules as m
import protocol as pr
from reception import run_batch

TAG = "匹配复核"
FIXED, WRONG, TIES = range(m.SIZE,m.SIZE+3)
ARMS = (m.FREE,m.RANDOM,FIXED,WRONG,TIES,m.FIRST,m.FIRST_RAND,m.LATE,m.LATE_RAND,m.LATE_CHARGE)
EXTRA = ("固定抽签","查询错位","仅并列抽签")
NAMES = {a:(m.NAMES+EXTRA)[a] for a in ARMS}
SIZE = len(ARMS)
STAMP = 0x41524339


def images():
    return [build(routing=True,observe=v) for v in (True,False)]


def trial(image, seed, arm, observed=True):
    require(arm in ARMS,"不支持的复核条件")
    lane=m.local_lane(seed)
    mode=16*ex.regime(seed,0)
    data=m.Lesson().tape(0)+bytes([arm])
    end,rows=pr.decode(image,seed*4+lane,mode,data,m.HEADER,m.ROW,STAMP,mode+32*arm,observed)
    kind=arm if arm<m.SIZE else m.FREE
    require(tuple(end)==m.audit(seed,0,lane,kind,rows,observed)[:2],"复核终态不符")
    return rows


def check(traces):
    require(tuple(traces)==ARMS,"复核条件缺失或顺序错误")
    for a in (m.FIRST,m.FIRST_RAND,m.LATE,m.LATE_RAND,m.LATE_CHARGE):
        t=12 if a in (m.FIRST,m.FIRST_RAND) else 36
        require(traces[a][:t]==traces[m.FREE][:t],"强制干预前不一致")


def sample(img,seed):
    traces={a:pr.pair(trial,img,11,seed,a) for a in ARMS}
    check(traces)
    return [[a,r] for a,r in traces.items()]


if __name__=="__main__":
    run_batch(TAG,SIZE,images,sample)
