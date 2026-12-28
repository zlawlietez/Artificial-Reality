/* 四个固定窗口。每个个体独占无设备分区，入口只接收公开输入。 */
#include <stdint.h>
#define CONTINUITY
#define SHIFTED_BANK
#define MODULE_PORTS
#include "world.h"
#include "organism.h"
#include "initial.h"
#include "module_ops.h"
#ifdef PROBE
#include "module_probe.h"
#endif

typedef struct {
    uint32_t stamp, seed, code, observed, elapsed, fuel;
    Byte final[CELLS];
    Sample rows[LIMIT];
} Record;
_Static_assert(sizeof(Record)==72+LIMIT*24 && sizeof(Record)<=65536, "report");

__attribute__((section(".entry"),noreturn))
void boot(uint32_t seed, uint32_t mode, uint32_t ticks) {
    Record *out=(void *)0x20000;
    Body *body=(void *)0x30000;
    const Input *input=(void *)0x31000;
    unsigned kind=input->condition, gen=mode&15, rule=1+(mode>>4);
#ifdef ROUTE_CHECK
    if (kind>=CONDITIONS && kind<CHECK_LIMIT) kind=FREE_MATCH;
#endif
    if (ticks!=LIMIT || gen>=8 || rule>2 || seed>=0x20000000u || kind>=CONDITIONS) {
        __asm__ volatile ("hlt" ::: "memory");
        __builtin_unreachable();
    }
    uint32_t world=seed/4, individual=8*seed+gen;
    fill(body->raw,120,individual^0x9e3779b9u);
    body->raw[SELECT]=255;
    World w={0};
    w.life[0]=w.pool=LIFE;
    w.fuel=LIMIT*SLICE;
    PublicNames names={0};
    unsigned t=0;
    for (; t<LIMIT && w.life[0]; ++t) {
        unsigned moved=t>=36, phase=moved ? t-36 : t%WINDOW, base=moved*WIDTH;
        if (!phase) {
            for (unsigned j=0; j<CELLS; ++j) w.cells[j]=0;
            fill(w.cells+base,WIDTH,moved ? (world*8+gen)^0xa5a5a5a5u : world);
        }
        if (t==24) {
            for (unsigned j=0; j<SLOTS; ++j) names.labels[j]=0;
            names.count=0;
            if (kind==FORGET) {
                for (unsigned j=128; j<256; ++j) body->raw[j]=0;
                body->raw[LIVE]=0;
            }
        }
        ++w.cells[base+phase%WIDTH];
        Byte pulse=pressure(COUPLED,t,w.life[0]);
        Ports ports={.tick=t,.individual=individual,.condition=kind,.input=input,
                     .names=&names,.out=&out->rows[t]};
#ifdef PROBE
        fixture(body,seed,t);
#endif
        Request r=decide(body,&ports,w.cells,base,pulse);
        Byte addr=r.addr;
        if (r.kind && addr/WIDTH!=moved) r.addr=63;
        Event e=settle(&w,t,0,1,r,pulse,0,rule);
        if (e.kind==DENIED) e.addr=addr;
        out->rows[t].event=e;
    }
    out->seed=seed;
#ifdef ROUTE_CHECK
    out->code=mode+32*input->condition;
#else
    out->code=mode+32*kind;
#endif
#ifdef COUNT_ACCESS
    out->observed=1;
#endif
    out->elapsed=t;
    out->fuel=w.fuel;
    for (unsigned j=0; j<CELLS; ++j) out->final[j]=w.cells[j];
#ifdef PROBE
    if (!w.life[0]) out->stamp=0x41525039;
#elif defined(ROUTE_CHECK)
    if (!w.life[0]) out->stamp=0x41524339;
#else
    if (!w.life[0]) out->stamp=0x41524d39;
#endif
    __asm__ volatile ("hlt" ::: "memory");
    __builtin_unreachable();
}
