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

#ifndef MODULE_PORTS
static Request step(Body *b, const Byte *visible, Byte pulse, unsigned mode,
                    unsigned budget
#ifdef EXPERIENCE
                    , const Byte *previous
#endif
#ifdef FEEDBACK
                    , const Byte *echo
#endif
                    ) {
    Request r = {0};
    b->acc ^= pulse;
    while (r.cost < budget) {
        Byte instruction = b->raw[b->pc++];
        Byte op = instruction & 15;
        Byte arg = b->raw[b->pc++];
        Byte x = b->raw[arg];
        ++r.cost;
        switch (op) {
            case 0: b->acc = arg; break;
            case 1:
#ifdef EXPERIENCE
                /* 仅在自选与消融对照中开放。地址与是否访问均由个体字节决定。 */
                if (previous && (instruction & 128)) {
                    b->acc = previous[arg];
                    break;
                }
#endif
                b->acc = x;
                break;
            case 2: b->raw[arg] = b->acc; break;
            case 3: b->acc += x; break;
            case 4: b->acc -= x; break;
            case 5: b->acc ^= x; break;
            case 6: b->acc &= x; break;
            case 7: b->acc |= x; break;
            case 8: b->acc <<= x & 7; break;
            case 9: b->acc >>= x & 7; break;
            case 10: if (b->acc) b->pc = arg; break;
            case 11:
#ifdef COUNT_ACCESS
                /* 仅计外部端口收到的分区请求，不记录取回的值。 */
                ++r.reads[(arg % 64) / WIDTH];
#endif
                b->acc = visible[arg % 64];
                break;
            case 12:
            case 13:
                r.kind = op == 12 ? WRITE : TRANSFER;
                r.addr = arg % 64;
                r.value = b->acc;
                r.target = arg >> 6;
                return r;
            case 14:
#ifdef FEEDBACK
                if (echo) {
                    b->acc = echo[arg & 3];
#ifdef COUNT_ACCESS
                    ++r.echoes;
#endif
                }
#else
                if (mode & EXTENDED) b->acc *= x;
#endif
                break;
            case 15: if (mode & EXTENDED) b->acc = x ? b->acc / x : 0; break;
        }
    }
    return r;
}
#endif
