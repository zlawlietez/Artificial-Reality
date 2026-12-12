"""专用的无设备虚拟机。来宾只接收数值参数，停机后只读固定报告区。"""
from contextlib import ExitStack
import ctypes as c
from pathlib import Path
import struct
import subprocess
import sys
import tempfile
import threading

ROOT = Path(__file__).resolve().parent
ENTRY, REPORT, RAM = 0x10000, 0x20000, 0x100000
REPORT_SIZE = 0x10000
U, Q, P = c.c_uint32, c.c_uint64, c.c_void_p


def build():
    """只编译并提取来宾指令，绝不在宿主启动生成的文件。"""
    with tempfile.TemporaryDirectory(dir=ROOT) as tmp:
        def call(*args):
            subprocess.run(args, cwd=tmp, check=True, timeout=30)

        call("gcc", "-pipe", "-std=c11", "-Os", "-Wall", "-Wextra", "-Werror",
             "-ffreestanding", "-fno-builtin", "-fno-stack-protector",
             "-mno-stack-arg-probe", "-mgeneral-regs-only", "-mno-red-zone",
             "-fno-asynchronous-unwind-tables", "-fno-ident",
             "-c", str(ROOT / "guest.c"), "-o", "guest.o")
        call("ld", "--image-base", "0", "--disable-reloc-section", "--no-insert-timestamp",
             "-T", str(ROOT / "guest.ld"), "-e", "boot", "guest.o", "-o", "image.pe")
        call("objcopy", "-j", ".text", "-O", "binary", "image.pe", "image.bin")
        image = (Path(tmp) / "image.bin").read_bytes()
        if not 0 < len(image) <= REPORT - ENTRY:
            raise RuntimeError("来宾映像大小异常")
        return image


def _platform():
    if sys.platform != "win32" or c.sizeof(P) != 8:
        raise RuntimeError("需要六十四位系统的硬件虚拟化平台，禁止降级运行")
    lib = c.WinDLL("WinHvPlatform.dll", winmode=0x800)
    signatures = {
        "GetCapability": (U, P, U, P),
        "CreatePartition": (P,),
        "SetPartitionProperty": (P, U, P, U),
        "SetupPartition": (P,),
        "DeletePartition": (P,),
        "MapGpaRange": (P, P, Q, Q, U),
        "CreateVirtualProcessor": (P, U, U),
        "DeleteVirtualProcessor": (P, U),
        "SetVirtualProcessorRegisters": (P, U, P, U, P),
        "RunVirtualProcessor": (P, U, P, U),
        "CancelRunVirtualProcessor": (P, U, U),
    }
    for name, args in signatures.items():
        fn = getattr(lib, "WHv" + name)
        fn.argtypes, fn.restype = args, U

    def invoke(name, *args):
        result = getattr(lib, "WHv" + name)(*args)
        if result:
            raise RuntimeError(f"虚拟化调用失败 {name} 0x{result:08x}，已停止")

    available, size = U(), U()
    invoke("GetCapability", 0, c.byref(available), 4, c.byref(size))
    if available.value != 1 or size.value != 4:
        raise RuntimeError("硬件虚拟化不可用，禁止降级运行")
    return invoke


def _registers(call, handle, seed, mode, ticks):
    # 长模式，平坦段。遵循本机编译器的调用约定，前三个参数用寄存器传递。
    def segment(selector, access):
        return struct.pack("<QIHH", 0, 0xffffffff, selector, access)

    regs = {
        0x1c: 0x80010033, 0x1e: 0x1000, 0x1f: 0x20, 0x2001: 0x500,
        0x13: segment(8, 0xa09b), 0x14: segment(16, 0xc093),
        0x12: segment(16, 0xc093), 0x15: segment(16, 0xc093),
        0x10: ENTRY, 0x11: 2, 4: RAM - 40, 1: seed, 2: mode, 8: ticks,
    }
    names = (U * len(regs))(*regs)
    values = b"".join(v if isinstance(v, bytes) else v.to_bytes(16, "little")
                      for v in regs.values())
    call("SetVirtualProcessorRegisters", handle, 0, names, len(regs), values)


def isolated(image, seed, mode, ticks):
    if not (0 < len(image) <= REPORT - ENTRY and 0 <= seed < 2**32
            and 0 <= mode <= 31 and (not mode & 8 or mode & 2) and 1 <= ticks <= 256):
        raise ValueError("参数越界")
    call = _platform()
    host = c.WinDLL("kernel32.dll", use_last_error=True)
    host.VirtualAlloc.argtypes = P, Q, U, U
    host.VirtualAlloc.restype = P
    host.VirtualFree.argtypes = P, Q, U
    with ExitStack() as stack:
        base = host.VirtualAlloc(None, RAM, 0x3000, 4)
        if not base:
            raise c.WinError(c.get_last_error())
        stack.callback(host.VirtualFree, base, 0, 0x8000)
        stack.callback(c.memset, base, 0, RAM)
        h = P()
        call("CreatePartition", c.byref(h))
        stack.callback(call, "DeletePartition", h)
        call("SetPartitionProperty", h, 0x1fff, c.byref(U(1)), 4)
        call("SetupPartition", h)
        # 来宾页表可读写、不可执行。二级映射独立限制代码与数据权限。
        for addr, value in [(0x1000, 0x2023), (0x2000, 0x3023), (0x3000, 0xe3)]:
            Q.from_address(base + addr).value = value
        c.memmove(base + ENTRY, image, len(image))
        for start, end, perms in [(0x1000, 0x4000, 3), (ENTRY, REPORT, 5), (REPORT, RAM, 3)]:
            call("MapGpaRange", h, base + start, start, end - start, perms)
        call("CreateVirtualProcessor", h, 0, 0)
        stack.callback(call, "DeleteVirtualProcessor", h, 0)
        _registers(call, h, seed, mode, ticks)
        context = c.create_string_buffer(4096)
        stop = threading.Event()

        def watchdog():
            while not stop.wait(5):
                call("CancelRunVirtualProcessor", h, 0, 0)

        timer = threading.Thread(target=watchdog, daemon=True)
        timer.start()
        try:
            call("RunVirtualProcessor", h, 0, context, len(context))
        finally:
            stop.set()
            timer.join()
        reason = U.from_buffer(context).value
        if reason != 8:
            raise RuntimeError(f"来宾异常退出，原因编号 {reason}，拒绝结果")
        return c.string_at(base + REPORT, REPORT_SIZE)
