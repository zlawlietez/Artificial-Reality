/* 只在来宾内填充初始化字节和抽取独立的调度选择。 */
static void fill(Byte *p, unsigned size, uint32_t x) {
    for (unsigned j=0; j<size; ++j) {
        x=x*1664525u+1013904223u;
        p[j]=x>>24;
    }
}

static unsigned draw(uint32_t seed, unsigned lane, unsigned bound) {
    uint32_t x=seed^((lane+1)*0x9e3779b9u);
    for (;;) {
        uint32_t z=x;
        z^=z>>16; z*=0x7feb352du;
        z^=z>>15; z*=0x846ca68bu;
        z^=z>>16;
        if (z>=(0u-bound)%bound) return z%bound;
        ++x;
    }
}
