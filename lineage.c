/* 每个无设备分区只有一个新生个体。唯一的跨代输入是外部记录中的十二帧。 */
#include <stdint.h>
#define CONTINUITY
#define SHIFTED_BANK
#include "world.h"
#include "organism.h"
#include "initial.h"

enum { WINDOW=12, GENERATIONS=8 };
typedef struct { Event event; Byte reads, source; } Sample;
typedef struct {
    uint32_t stamp, seed, generation, observed, elapsed, fuel;
    Byte final[CELLS];
    Sample rows[LIMIT];
} Record;
_Static_assert(sizeof(Sample)==14 && sizeof(Record)==72+LIMIT*14, "layout");

__attribute__((section(".entry"),noreturn))
void boot(uint32_t seed, uint32_t gen, uint32_t ticks) {
    Record *out=(void *)0x20000;
    Body *body=(void *)0x30000;
    const Byte *trace=(void *)0x31000;
#ifdef RECEPTION
    unsigned access=trace[48];
    if (access>3) {
        __asm__ volatile ("hlt" ::: "memory");
        __builtin_unreachable();
    }
#endif
#ifdef EXCHANGE
    unsigned rule=1, early=0;
    uint32_t world=seed;
    /* 四条谱系共用外部题目，个体各自初始化。判据对实验体不可见。 */
    rule+=gen>>4;
    gen&=15;
    world=seed/4;
    early=1;
#endif
    if (ticks!=LIMIT || gen>=GENERATIONS || seed>=0x20000000u) {
        __asm__ volatile ("hlt" ::: "memory");
        __builtin_unreachable();
    }
    uint32_t individual=GENERATIONS*seed+gen;
    fill(body->raw,256,individual^0x9e3779b9u);
    World w={0};
    w.life[0]=LIFE;
    w.fuel=LIMIT*SLICE;
    unsigned t=0;
    for (; t<LIMIT && w.life[0]; ++t) {
        unsigned moved=t>=2*WINDOW;
        unsigned phase=moved ? t-2*WINDOW : t%WINDOW;
        unsigned base=moved*WIDTH;
        if (!phase) {
            /* 同谱系原环境相同。测试换到不相交的位置，重新生成内容。 */
#ifdef EXCHANGE
            uint32_t key=moved ? (world*GENERATIONS+gen)^0xa5a5a5a5u : world;
#else
            uint32_t key=moved ? individual^0xa5a5a5a5u : seed;
#endif
            for (unsigned j=0; j<CELLS; ++j) w.cells[j]=0;
            fill(w.cells+base,WIDTH,key);
        }
#ifdef EXCHANGE
        if (t==(early ? 0 : WINDOW)) w.pool=LIFE;
#else
        if (t==WINDOW) w.pool=LIFE;
#endif
        ++w.cells[base+phase%WIDTH];
        Byte visible[64]={0};
        for (unsigned j=0; j<WIDTH; ++j) {
            visible[base+j]=w.cells[base+j];
            if (t<WINDOW) visible[CELLS+j]=trace[4*t+j%4];
#ifdef RECEPTION
            if (!(access&1)) visible[CELLS+j]=0;
#endif
        }
        Byte pulse=pressure(COUPLED,t,w.life[0]);
        Request r=step(body,visible,pulse,COUPLED,SLICE);
        unsigned source=0;
        if (t<WINDOW) {
            unsigned q=draw(individual,t*3,100);
            if (q<15) {
                r.kind=WRITE;
                r.addr=draw(individual,t*3+1,64);
                r.value=draw(individual,t*3+2,256);
                source=1;
#ifdef RECEPTION
            } else if ((access&2) && q<75 && trace[4*t]>=WRITE) {
#else
            } else if (q<75 && trace[4*t]>=WRITE) {
#endif
                r.kind=WRITE;
                r.addr=trace[4*t+1];
                r.value=trace[4*t+2];
                source=2;
            }
        }
        /* 只开放一个库。先拒绝其他库，再沿用同一高位判据和递减补给。 */
        Byte addr=r.addr;
        if (r.kind && addr/WIDTH!=moved) r.addr=63;
#ifdef EXCHANGE
        Event e=settle(&w,t,0,1,r,pulse,0,rule);
#else
        Event e=settle(&w,t,0,1,r,pulse,0,1);
#endif
        if (e.kind==DENIED) e.addr=addr;
        out->rows[t].event=e;
#ifdef COUNT_ACCESS
        out->rows[t].reads=r.reads[3];
        out->rows[t].source=source;
#else
        (void)source;
#endif
    }
    out->seed=seed;
    out->generation=gen;
#ifdef COUNT_ACCESS
    out->observed=1;
#endif
    out->elapsed=t;
    out->fuel=w.fuel;
    for (unsigned j=0; j<CELLS; ++j) out->final[j]=w.cells[j];
#ifdef EXCHANGE
    out->generation=gen+16*(rule-1);
#ifdef RECEPTION
    out->generation+=32*access;
    if (!w.life[0]) out->stamp=0x41525231;
#else
    if (!w.life[0]) out->stamp=0x41525831;
#endif
#else
    if (!w.life[0]) out->stamp=0x41524c31;
#endif
    __asm__ volatile ("hlt" ::: "memory");
    __builtin_unreachable();
}
