/* 每次从完整时间片边界启动。私有字节只在来宾内作为个体使用。 */
#include <stdint.h>
#define CONTINUITY
#include "world.h"
#include "organism.h"

enum { OWN = 0, PULSES = 1, EXTERNAL = 2 };

typedef struct {
    World w;
    uint32_t start, fresh, rule, shift, playback;
    Byte schedule[MAX_TICKS][MAX_N][4];
} Input;

typedef struct {
    Byte reads[4], kind, addr, value, target;
} Ports;

_Static_assert(sizeof(Body) == 258 && sizeof(World) == 68, "layout");
_Static_assert(sizeof(Report) <= 0x4000 && sizeof(Input) <= 0x1000, "capacity");
_Static_assert(sizeof(Ports) == 8 && sizeof(Ports) * MAX_TICKS * MAX_N <= 0xc000, "ports");

static void initialize_bytes(Byte *raw, uint32_t x) {
    for (unsigned j = 0; j < 256; ++j) {
        x = x * 1664525u + 1013904223u;
        raw[j] = x >> 24;
    }
}

static void birth(Body *b, uint32_t x) {
    initialize_bytes(b->raw, x);
    b->acc = b->pc = 0;
}

__attribute__((section(".entry"),noreturn))
void boot(uint32_t seed, uint32_t mode, uint32_t end) {
    Report *out = (void *)0x20000;
    Ports *ports = (void *)0x24000;
    Body *body = (void *)0x30000;
    Input *in = (void *)0x31000;
    World *w = &in->w;
    unsigned n = mode & GROUP ? MAX_N : 1;
    if (in->fresh)
        for (unsigned i = 0; i < n; ++i)
            if (w->life[i]) birth(body + i, seed ^ (0x9e3779b9u * (i + 1)));
#ifdef EXPERIENCE
    /* 第四、五种条件的只读页始终位于个体密封区，不经过端口或报告。 */
    Byte (*pages)[256] = (void *)(body + n);
    int history = (in->playback == 4 || in->playback == 5) && in->start >= 12;
    if (history && (in->start == 12 || in->start == 24 || in->start == 36)) {
        for (unsigned i = 0; i < n; ++i) {
            if (!w->life[i]) continue;
            if (in->playback == 4) {
                for (unsigned j = 0; j < 256; ++j) pages[i][j] = body[i].raw[j];
            } else {
                /* 整页消融。保留活体与接口，用该个体的出生页代替整张旧页。 */
                initialize_bytes(pages[i], seed ^ (0x9e3779b9u * (i + 1)));
            }
        }
    }
#endif

    for (unsigned j = 0; j < CELLS; ++j) out->initial[j] = w->cells[j];
    out->seed = seed;
    out->mode = mode;
    out->requested = end;
    unsigned t = in->start, count = 0;
    for (; t < end && w->fuel; ++t) {
        unsigned start = count, clock = t + in->shift;
        for (unsigned k = 0; k < n && w->fuel; ++k) {
            unsigned id = (k + t) % n;
            if (!w->life[id]) continue;
#ifdef EXPERIENCE
            unsigned phase = in->playback == 6 ? t : (t < 36 ? t % 12 : t - 36);
            if (count == start) advance(w, phase);
#else
            if (count == start) advance(w, t);
#endif
            Byte visible[64] = {0};
            for (unsigned j = 0; j < CELLS; ++j)
                if (allowed(j, clock)) visible[j] = w->cells[j];
            const Byte *tape = in->schedule[t][id];
            Byte p = in->playback == PULSES ? tape[0] : pressure(mode, t, w->life[id]);
            unsigned ops = mode ^ ((mode & MIXED) && id == 1 ? EXTENDED : 0);
            unsigned budget = w->fuel < SLICE ? w->fuel : SLICE;
#ifdef EXPERIENCE
            Request r = step(body + id, visible, p, ops, budget, history ? pages[id] : 0);
#else
            Request r = step(body + id, visible, p, ops, budget);
#endif
#ifdef COUNT_ACCESS
            for (unsigned j = 0; j < 4; ++j) ports[count].reads[j] = r.reads[j];
#endif
            /* 外部回放组只结算供体的公开事件，保留本体的真实请求以供对照。
               被拒写请求绝不导出其数据或目标。 */
            if (in->playback == EXTERNAL) {
                Ports *a = ports + count;
                a->kind = r.kind;
                a->addr = r.addr;
                if (r.kind && !allowed(r.addr, clock)) a->kind = DENIED;
                if (a->kind >= WRITE) {
                    a->value = r.value;
                    a->target = r.kind == TRANSFER ? r.target % n : id;
                }
                r.kind = tape[0] == DENIED ? WRITE : tape[0];
                r.addr = tape[1];
                r.value = tape[2];
                r.target = tape[3];
            }
            out->events[count++] = settle(w, t, id, n, r, p, clock, in->rule);
        }
        if (start == count) break;
    }
    out->elapsed = t;
    out->count = count;
    out->fuel = w->fuel;
    out->pool = w->pool;
    for (unsigned i = 0; i < n; ++i) {
        out->life[i] = w->life[i];
        if (!w->life[i]) {
            volatile Byte *p = (volatile Byte *)(body + i);
            for (unsigned j = 0; j < sizeof(Body); ++j) p[j] = 0;
#ifdef EXPERIENCE
            if (history)
                for (unsigned j = 0; j < 256; ++j) ((volatile Byte *)pages[i])[j] = 0;
#endif
        }
    }
    for (unsigned j = 0; j < CELLS; ++j) out->final[j] = w->cells[j];
#ifdef EXPERIENCE
    out->magic = 0x41523033;
#else
    out->magic = 0x41523032;
#endif
    __asm__ volatile ("hlt" ::: "memory");
    __builtin_unreachable();
}
