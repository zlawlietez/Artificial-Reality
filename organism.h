/* 无原生执行、指针操作、文件、网络、系统调用或内部导出指令。
   程序和数据使用同一片字节空间。指令指针与累加器均按八位回绕。 */
typedef struct {
    Byte raw[256], pc, acc;
} Body;

/* 待检验的人工先验。生命不足时施加单比特干扰，补给降低频度。
   时钟和生命值只在边界计算，不告诉实验体哪个行为能取得补给。 */
static Byte pressure(unsigned mode, unsigned t, unsigned life) {
    if (!(mode & COUPLED) || life >= LIFE) return 0;
    unsigned period = life > 32 ? 8 : life > 16 ? 4 : 1;
    return t % period == 0;
}

static Request step(Body *b, const Byte *visible, Byte pulse, unsigned mode,
                    unsigned budget) {
    Request r = {0};
    b->acc ^= pulse;
    while (r.cost < budget) {
        Byte op = b->raw[b->pc++] & 15;
        Byte arg = b->raw[b->pc++];
        Byte x = b->raw[arg];
        ++r.cost;
        switch (op) {
            case 0: b->acc = arg; break;
            case 1: b->acc = x; break;
            case 2: b->raw[arg] = b->acc; break;
            case 3: b->acc += x; break;
            case 4: b->acc -= x; break;
            case 5: b->acc ^= x; break;
            case 6: b->acc &= x; break;
            case 7: b->acc |= x; break;
            case 8: b->acc <<= x & 7; break;
            case 9: b->acc >>= x & 7; break;
            case 10: if (b->acc) b->pc = arg; break;
            case 11: b->acc = visible[arg % 64]; break;
            case 12:
            case 13:
                r.kind = op == 12 ? WRITE : TRANSFER;
                r.addr = arg % 64;
                r.value = b->acc;
                r.target = arg >> 6;
                return r;
            case 14: if (mode & EXTENDED) b->acc *= x; break;
            case 15: if (mode & EXTENDED) b->acc = x ? b->acc / x : 0; break;
        }
    }
    return r;
}
