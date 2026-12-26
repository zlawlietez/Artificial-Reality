/* 公开世界、操作请求与外部记录。个体没有获取世界指针的指令。 */
typedef uint8_t Byte;
enum {
    BANKS = 3, WIDTH = 16, CELLS = BANKS * WIDTH, MAX_N = 3,
    LIFE = 48, LIMIT = 96, SLICE = 8, MAX_TICKS = 256,
    QUIET = 0, DENIED = 1, WRITE = 2, TRANSFER = 3,
    COUPLED = 1, GROUP = 2, EXTENDED = 4, MIXED = 8, NO_GRANTS = 16
};

typedef struct {
    Byte cells[CELLS], life[MAX_N], hits[MAX_N][BANKS];
    uint32_t pool, fuel;
} World;

#ifndef QUESTIONS
/* 三种不同的时变访问条件。权限在读写两端执行。 */
static int allowed(unsigned addr, unsigned t) {
    if (addr >= CELLS) return 0;
    switch (addr / WIDTH) {
        case 0: return 1;
        case 1: return t % 4 < 2;
        default: return t % 8 == 7;
    }
}

#ifndef SHIFTED_BANK
static void advance(World *w, unsigned t) {
    unsigned k = t % WIDTH;
    w->cells[k] += 1;
    w->cells[WIDTH + k] ^= w->cells[(k + 1) % WIDTH];
    w->cells[2 * WIDTH + k] += w->cells[WIDTH + (k + 3) % WIDTH];
}
#endif
#endif

typedef struct {
    Byte kind, addr, value, target, cost;
#ifdef COUNT_ACCESS
    Byte reads[4];
#ifdef FEEDBACK
    Byte echoes;
#endif
#endif
} Request;

typedef struct {
    Byte tick, id, cost, kind, addr, before, after, target;
    Byte gain, remaining, pool, pressure;
} Event;

typedef struct {
    uint32_t magic, seed, mode, requested, elapsed, count, fuel, pool;
    Byte initial[CELLS], final[CELLS], life[MAX_N], replay;
    Event events[MAX_N * MAX_TICKS];
} Report;
_Static_assert(sizeof(Event) == 12 && sizeof(Report) <= 65536, "report");

#ifndef QUESTIONS
/* 外部规则只结算有效改写。重复收益依次递减，独立于驱动开关。 */
#ifdef CONTINUITY
static Event settle(World *w, unsigned t, unsigned id, unsigned n, Request r,
                    Byte pulse, unsigned clock, unsigned rule) {
#else
static Event apply(World *w, unsigned t, unsigned id, unsigned n, Request r, Byte pulse) {
    const unsigned clock = t;
#endif
    Event e = {.tick=t, .id=id, .cost=r.cost, .kind=r.kind, .target=id, .pressure=pulse};
    w->fuel -= r.cost;
    if (r.kind == WRITE || r.kind == TRANSFER) {
        e.addr = r.addr;
        if (!allowed(r.addr, clock)) {
            e.kind = DENIED;
        } else {
            unsigned bank = r.addr / WIDTH;
            unsigned peer = bank * WIDTH + (r.addr + 1) % WIDTH;
            e.before = w->cells[r.addr];
            e.after = w->cells[r.addr] = r.value;
            if (r.kind == TRANSFER) e.target = r.target % n;
            /* 临时的外部有效性标准，不向个体发送答案或得分。 */
#ifdef CONTINUITY
            unsigned diff = e.after ^ w->cells[peer];
            int eligible = rule ? (diff >> 6) == (rule == 2 ? 3u : 0u) : !(diff & 3);
            if (e.before != e.after && eligible) {
#else
            if (e.before != e.after && (e.after & 3) == (w->cells[peer] & 3)) {
#endif
                Byte *hits = &w->hits[id][bank];
                unsigned gain = *hits < 3 ? 8u >> *hits : 1u;
                Byte *life = &w->life[e.target];
                if (gain > w->pool) gain = w->pool;
                if (gain > LIMIT - (unsigned)*life) gain = LIMIT - (unsigned)*life;
                if (*life && gain) {
                    *life += gain;
                    w->pool -= gain;
                    e.gain = gain;
                    if (*hits < 3) ++*hits;
                }
            }
        }
    }
    e.remaining = --w->life[id];
    e.pool = w->pool;
    return e;
}
#endif
