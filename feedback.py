"""最终动作感知与演示期真实补给分开开关。附加等长全零读取对照。"""
from struct import Struct

from audit import require
import imitation as im
from isolate import build
import protocol as pr

TAG = "动作感知"
ARMS = (2, 3, 4, 6, 7)
SENSE = ("关闭", "最终动作", "全零")
MODES = (0, 1, 2, 4, 5, 6)
SIZE = 1 + len(ARMS)*len(MODES)
ROW = Struct("<15B")


def images():
    return [build(**{k: True}, observe=v) for k in ("feedback", "imitation") for v in (True, False)]


def audit(seed, mode, arm, tape, rows, observed=True):
    require(mode in MODES and arm in ARMS, "未知条件")
    im.check_input(arm, tape)
    for r in rows:
        require(len(r)==15 and type(r[-1]) is int and 0 <= r[-1] <= r[2]-r[12], "回传计数异常")
        require((observed and mode % 4) or not r[-1], "不应有回传计数")
    return im.audit_rows(seed, arm, [r[:14] for r in rows], tape, observed, early=mode>=4)


def trial(image, seed, mode, arm, tape, observed=True):
    require(mode in MODES and arm in ARMS, "参数越界")
    im.check_input(arm, tape)
    tail, rows = pr.decode(image, seed, mode, tape+bytes([arm]), im.HEADER, ROW,
                           0x41524631, arm+16*mode, observed)
    require(tuple(tail) == audit(seed, mode, arm, tape, rows, observed)[:2], "终态不符")
    return rows


def sample(img, seed):
    teacher = pr.pair(im.trial, img[2:], 2, seed, 0, im.BLANK)
    entries = [[-1, 0, teacher]]
    for arm in ARMS:
        tape = im.relay(seed, arm, [teacher])
        for mode in MODES:
            rows = pr.pair(trial, img, 3, seed, mode, arm, tape)
            if mode == 0:
                require([r[:14] for r in rows] == im.trial(img[2], seed, arm, tape),
                        "关闭新开关后偏离原实验")
            entries.append([mode, arm, rows])
    return entries


if __name__ == "__main__":
    pr.main(TAG, images, sample, SIZE, extra=len(ARMS))
