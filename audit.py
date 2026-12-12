"""独立复核公开事件。这里没有实验体，也不会接收或还原其内部数据。"""
from struct import Struct

HEADER = Struct("<8I48s48s3BB")
EVENT = Struct("<12B")
FIELDS = "时刻 个体 指令数 操作 地址 原值 新值 接收者 延寿 余寿 余池 扰动".split()


def require(ok, reason):
    if not ok:
        raise ValueError("拒绝报告：" + reason)


def available(t, addr):
    masks = (0xff, 0x33, 0x80, 0)
    return addr < 64 and bool(masks[addr // 16] & (1 << (t % 8)))


def audit(data, seed, mode, ticks):
    require(len(data) == 65536, "长度异常")
    (tag, key, config, end, elapsed, count, fuel, pool, start, finish,
     a, b, c, replay) = HEADER.unpack_from(data)
    require((tag, key, config, end) == (0x41523031, seed, mode, ticks), "配置不符")
    require(replay == 1, "回滚重演不一致")
    n = 3 if mode & 2 else 1
    require(1 <= elapsed <= ticks and elapsed <= count <= elapsed * n, "事件数异常")
    life = [48] * n
    left = 0 if mode & 16 else sum(life)
    budget = 768 * n
    hits = [[0] * 3 for _ in life]
    cells = bytearray(start)
    events = []
    for t in range(elapsed):
        require(any(life) and budget, "终止后仍有活动")
        k = t % 16
        cells[k] = (cells[k] + 1) % 256
        cells[16+k] ^= cells[(k+1) % 16]
        cells[32+k] = (cells[32+k] + cells[16+(k+3) % 16]) % 256
        for j in range(n):
            i = (j + t) % n
            if not life[i] or not budget:
                continue
            require(len(events) < count, "缺失事件")
            row = EVENT.unpack_from(data, HEADER.size + len(events) * EVENT.size)
            time, actor, spent, kind, addr, old, new, dest, gain, rest, bank, pulse = row
            require((time, actor) == (t, i), "轮转顺序错误")
            require(1 <= spent <= min(8, budget), "计算超限")
            period = 1 if life[i] <= 16 else 4 if life[i] <= 32 else 8
            expected = bool(mode & 1 and life[i] < 48 and t % period == 0)
            require(pulse == expected, "生存扰动错误")
            require(dest < n and (kind == 3 or dest == i), "接收者错误")
            reward = 0
            if kind == 0:
                require(not (addr or old or new) and spent == min(8, budget), "空转错误")
            elif kind == 1:
                require(addr < 64 and not available(t, addr) and not (old or new), "拒绝记录错误")
            else:
                require(kind in (2, 3) and available(t, addr), "越权改写")
                require(cells[addr] == old, "改写前状态不符")
                cells[addr] = new
                zone, offset = divmod(addr, 16)
                peer = cells[zone * 16 + (offset + 1) % 16]
                if life[dest] and old != new and (peer - new) % 4 == 0:
                    reward = min((8, 4, 2, 1)[min(hits[i][zone], 3)], left, 96-life[dest])
                    hits[i][zone] += int(reward > 0)
            life[dest] += reward
            life[i] -= 1
            left -= reward
            budget -= spent
            require((gain, rest, bank) == (reward, life[i], left), "资源账目不符")
            events.append(dict(zip(FIELDS, row)))
    require(elapsed == ticks or not any(life) or not budget, "过早终止")
    require((count, fuel, pool) == (len(events), budget, left), "总量不符")
    require([a, b, c] == life + [0] * (3-n) and cells == finish, "终态不符")
    changes = sum(e["原值"] != e["新值"] for e in events)
    return {
        "种子": seed, "模式": mode, "时限": ticks, "步数": elapsed,
        "个体周期合计": count, "实际改写次数": changes,
        "剩余寿命": life, "延寿合计": sum(life) + count - 48*n,
        "剩余延寿池": pool, "剩余计算量": fuel,
        "初态": start.hex(), "终态": finish.hex(), "回滚一致": True, "事件": events,
    }
