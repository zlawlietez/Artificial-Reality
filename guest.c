#include <stdint.h>
#include "world.h"
#include "organism.h"

typedef struct {
    World world;
    Body bodies[MAX_N];
    unsigned time;
} State;

/* 各自独立的初始化序列。空种子也不会生成全零序列。 */
static void fill(Byte *p, unsigned size, uint32_t x) {
    for (unsigned i = 0; i < size; ++i) {
        x = x * 1664525u + 1013904223u;
        p[i] = x >> 24;
    }
}

static void init(State *s, uint32_t seed, unsigned n) {
    fill(s->world.cells, CELLS, seed);
    s->world.pool = LIFE * n;
    s->world.fuel = SLICE * LIMIT * n;
    for (unsigned id = 0; id < n; ++id) {
        fill(s->bodies[id].raw, 256, seed ^ (0x9e3779b9u * (id + 1)));
        s->world.life[id] = LIFE;
    }
}

static unsigned run(State *s, Report *out, unsigned mode, unsigned n,
                    unsigned end, unsigned count, int verify) {
    World *w = &s->world;
    while (s->time < end && w->fuel) {
        unsigned t = s->time;
        unsigned start = count;
        for (unsigned k = 0; k < n && w->fuel; ++k) {
            unsigned id = (k + t) % n;
            if (!w->life[id]) continue;
            if (count == start) advance(w, t);
            Byte visible[64] = {0};
            for (unsigned j = 0; j < CELLS; ++j)
                if (allowed(j, t)) visible[j] = w->cells[j];
            Byte p = pressure(mode, t, w->life[id]);
            unsigned budget = w->fuel < SLICE ? w->fuel : SLICE;
            unsigned ops = mode;
            if ((mode & MIXED) && id == 1) ops ^= EXTENDED;
            Request r = step(&s->bodies[id], visible, p, ops, budget);
            Event e = apply(w, t, id, n, r, p);
            if (verify) {
                const Byte *old = (const Byte *)&out->events[count];
                for (unsigned j = 0; j < sizeof e; ++j)
                    if (old[j] != ((const Byte *)&e)[j]) out->replay = 0;
            } else {
                out->events[count] = e;
            }
            ++count;
        }
        if (count == start) break;
        ++s->time;
    }
    return count;
}

__attribute__((section(".entry"),noreturn))
void boot(uint32_t seed, uint32_t mode, uint32_t ticks) {
    Report *out = (void *)0x20000;
    unsigned n = mode & GROUP ? MAX_N : 1;
    State s = {0};
    init(&s, seed, n);
    if (mode & NO_GRANTS) s.world.pool = 0;
    for (unsigned i = 0; i < CELLS; ++i) out->initial[i] = s.world.cells[i];
    out->seed = seed;
    out->mode = mode;
    out->requested = ticks;
    unsigned cut = ticks < LIFE ? ticks / 2 : LIFE / 2;
    unsigned mid = run(&s, out, mode, n, cut, 0, 0);
    State checkpoint = s;
    out->count = run(&s, out, mode, n, ticks, mid, 0);
    out->elapsed = s.time;
    out->fuel = s.world.fuel;
    out->pool = s.world.pool;
    for (unsigned i = 0; i < CELLS; ++i) out->final[i] = s.world.cells[i];
    for (unsigned i = 0; i < n; ++i) out->life[i] = s.world.life[i];
    /* 整块还原，不提供个体内存解释或导出接口。仅比较公开事件。 */
    out->replay = 1;
    s = checkpoint;
    unsigned again = run(&s, out, mode, n, ticks, mid, 1);
    if (again != out->count || s.time != out->elapsed) out->replay = 0;
    out->magic = 0x41523031;
    __asm__ volatile ("hlt" ::: "memory");
    __builtin_unreachable();
}
