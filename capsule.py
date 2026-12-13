"""启动器专用的密封传送。没有返回私有明文的函数。"""
import ctypes as c
from hashlib import sha256
import json
import struct

from audit import audit, require
from isolate import P, U, isolated

BODY = 258


class Blob(c.Structure):
    _fields_ = [("length", U), ("address", P)]


def _protect(address, size, binding, sealed=None):
    """只在系统缓冲区与来宾内存之间转移明文。返回值最多为密文。"""
    crypt = c.WinDLL("crypt32.dll", winmode=0x800, use_last_error=True)
    kernel = c.WinDLL("kernel32.dll", winmode=0x800)
    kernel.LocalFree.argtypes, kernel.LocalFree.restype = [P], P
    enc = sealed is None
    api = crypt.CryptProtectData if enc else crypt.CryptUnprotectData
    api.argtypes = [P, P, P, P, P, U, P]
    api.restype = c.c_int
    entropy = c.create_string_buffer(binding)
    salt = Blob(len(binding), c.addressof(entropy))
    if enc:
        source = Blob(size, address)
    else:
        packet = c.create_string_buffer(sealed)
        source = Blob(len(sealed), c.addressof(packet))
    result = Blob()
    try:
        if not api(c.byref(source), None, c.byref(salt), None, None, 1, c.byref(result)):
            raise OSError(c.get_last_error(), "密封状态校验失败，禁止重生或降级")
        if enc:
            return c.string_at(result.address, result.length)
        require(result.length == size, "密封长度异常")
        c.memmove(address, result.address, size)
    finally:
        if result.address:
            c.memset(result.address, 0, result.length)
            kernel.LocalFree(result.address)


def _context(key, ledger):
    return sha256(json.dumps([key, ledger], separators=(",", ":")).encode()).digest()


def _pack(ledger, shift, rule, control, tape, fresh):
    tick, life, pool, budget, hits, cells = ledger
    public = struct.pack("<48s3s9s7I", bytes.fromhex(cells), bytes(life),
                         bytes(sum(hits, [])), pool, budget, tick, fresh, rule, shift, control)
    schedule = bytearray(256 * 3 * 4)
    for (t, i), e in tape.items():
        pos = (3*t + i) * 4
        if control == 1:
            schedule[pos] = e[11]
        elif control == 2:
            schedule[pos:pos+4] = bytes((e[3], e[4], e[6], e[7]))
    return public + schedule


def advance(image, seed, mode, end, key, prior, sealed, segment, fresh):
    """只接受活动个体的当前密封件。复核成功后才产生新密封件。"""
    ledger, shift, rule, control, tape, observed = segment
    n = 3 if mode & 2 else 1
    require(0 <= ledger[0] < end <= 256 and any(ledger[1]) and ledger[3] > 0, "终止或时序错误")
    require(len(ledger[1]) == n and ledger[:5] == prior[:5], "生命账目改变")
    require(rule in (0, 1, 2) and 0 <= shift <= 7 and control in range(7), "未知环境")
    size = n * (BODY + (256 if control in (4, 5) else 0))
    require(size <= 4096, "密封区域越界")
    require(fresh == (sealed is None), "缺失密封件或重复初始化")
    params = _pack(ledger, shift, rule, control, tape, fresh)
    require(len(params) == 3160, "输入布局异常")

    class Transfer:
        def prepare(self, private, world):
            if not fresh:
                _protect(private, size, _context(key, prior), sealed)
            c.memmove(world, params, len(params))

        def finish(self, private, raw):
            self.after, self.rows = audit(raw, seed, mode, end, segment=segment)
            self.packet = (_protect(private, size, _context(key, self.after))
                           if any(self.after[1]) else None)

    bridge = Transfer()
    isolated(image, seed, mode, end, transfer=bridge)
    return bridge.after, bridge.rows, bridge.packet
