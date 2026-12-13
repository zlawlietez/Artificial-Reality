"""仅供外部事件流。位置固定的数字字段，不透传任意属性、文本或二进制块。"""
import json
import re

GROUPS = ("单体", "同构三体", "混合三体")
ARMS = ("延续迁移", "原境延续", "迁移不反转", "每轮新生", "扰动回放", "外界回放", "关闭扰动")
MEMORY = ("自主延续", "自选旧页", "完整新生", "旧页消融",
          "自主不反转", "旧页不反转", "自主不恢复", "旧页不恢复",
          "原种固定", "新种固定", "原种均衡", "新种均衡", "延续固定", "延续均衡")


def check(ok):
    if not ok:
        raise ValueError("公开事件格式异常")


def integer(x, lo=0, hi=255):
    return type(x) is int and lo <= x <= hi


def validate(part):
    check(type(part) is list and len(part) == 12)
    version, series, seed, g, arm, source, shift, rule, fresh, start, events, end = part
    check(version in (2, 3) and all(integer(x, 0, 2**32-1) for x in part[:9]))
    check(g < len(GROUPS) and rule in (1, 2) and fresh < 2)
    check((arm < len(ARMS) and shift in (0, 3)) if version == 2 else
          (arm < len(MEMORY) and shift < 8))
    n = 3 if g else 1
    for ledger in (start, end):
        check(type(ledger) is list and len(ledger) == 6)
        t, life, pool, budget, hits, cells = ledger
        check(integer(t, 0, 256) and integer(pool, 0, 48*n) and integer(budget, 0, 768*n))
        check(type(life) is list and len(life) == n and all(integer(v, 0, 96) for v in life))
        check(type(hits) is list and len(hits) == n)
        check(all(type(h) is list and len(h) == 3 and all(integer(v) for v in h) for h in hits))
        check(isinstance(cells, str) and re.fullmatch("[0-9a-f]{96}", cells))
    check(start[0] < end[0] and type(events) is list and 0 < len(events) <= n*(end[0]-start[0]))
    for row in events:
        check(type(row) is list and len(row) == 20 and all(integer(x) for x in row))
        check(start[0] <= row[0] < end[0] and row[1] < n and 1 <= row[2] <= 8)
        check(row[3] < 4 and row[4] < 64 and row[7] < n and row[11] <= 1)
        check(row[16] < 4 and row[17] < 64 and row[19] < n)
        check(row[3] >= 2 or not (row[5] or row[6]))
        check(row[16] >= 2 or not (row[18] or row[19]))
        check((version == 2 and arm == 5) or not any(row[16:]))
    return part


def encode(part):
    return json.dumps(validate(part), separators=(",", ":")).encode("ascii") + b"\n"


def records(path, offset=0):
    """只发布完整行，忽略仍在写入的尾部。"""
    with path.open("rb") as f:
        f.seek(offset)
        while line := f.readline(100000):
            if len(line) >= 100000:
                raise ValueError("记录过长")
            if not line.endswith(b"\n"):
                break
            yield f.tell(), validate(json.loads(line))
