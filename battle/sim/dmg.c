// Minimal DMG core: just enough to run Pokemon Red's link-cable code. Test harness only.
#include <stdint.h>
#include <stdlib.h>
#include <string.h>

enum { rB, rC, rD, rE, rH, rL, rF, rA };
enum { EV_VBLANK = 1, EV_SER_FALL = 2, EV_SER_DONE = 4, EV_BREAK = 8 };

typedef struct {
    uint8_t r[8];
    uint16_t sp, pc;
    int ime, ei, halted;
    uint8_t *rom; uint32_t romsz;
    uint8_t sram[0x8000], vram[0x2000], wram[0x2000], oam[0x100], io[0x80], hram[0x80], ie;
    int rombank, rambank, ramen;
    uint16_t div;
    int dot;
    uint8_t btn;
    uint64_t t;
    int s_active, s_clk, s_bits, s_fallen;
    uint64_t s_write, s_fall, s_rise;   // T-cycle stamps: SC write, first falling edge, last rising edge
    uint8_t s_out, s_in;
    int ev;
    struct { uint16_t pc; uint8_t bank; } bp[8];
    int nbp, hit, resume;                // breakpoints: hit = index of the one that stopped us
} GB;

static uint8_t rd(GB *g, uint16_t a) {
    if (a < 0x4000) return g->rom[a];
    if (a < 0x8000) return g->rom[((uint32_t)g->rombank * 0x4000 + (a - 0x4000)) % g->romsz];
    if (a < 0xA000) return g->vram[a - 0x8000];
    if (a < 0xC000) return (g->ramen && g->rambank < 4) ? g->sram[g->rambank * 0x2000 + a - 0xA000] : 0xFF;
    if (a < 0xE000) return g->wram[a - 0xC000];
    if (a < 0xFE00) return g->wram[a - 0xE000];
    if (a < 0xFF00) return a < 0xFEA0 ? g->oam[a - 0xFE00] : 0;
    if (a >= 0xFF80) return a == 0xFFFF ? g->ie : g->hram[a - 0xFF80];
    switch (a) {
    case 0xFF00: {
        uint8_t v = g->io[0] & 0x30, lo = 0x0F;
        if (!(v & 0x10)) lo &= ~(g->btn >> 4);
        if (!(v & 0x20)) lo &= ~(g->btn & 0x0F);
        return 0xC0 | v | (lo & 0x0F);
    }
    case 0xFF02: return g->io[2] | 0x7E;
    case 0xFF04: return g->div >> 8;
    case 0xFF0F: return g->io[0x0F] | 0xE0;
    case 0xFF41: {
        int ly = g->io[0x44], mode = 0;
        if (g->io[0x40] & 0x80) mode = ly >= 144 ? 1 : g->dot < 80 ? 2 : g->dot < 252 ? 3 : 0;
        return 0x80 | (g->io[0x41] & 0x78) | (ly == g->io[0x45] ? 4 : 0) | mode;
    }
    }
    return g->io[a - 0xFF00];
}

static void wr(GB *g, uint16_t a, uint8_t v) {
    if (a < 0x2000) { g->ramen = (v & 0x0F) == 0x0A; return; }
    if (a < 0x4000) { g->rombank = (v & 0x7F) ? (v & 0x7F) : 1; return; }
    if (a < 0x6000) { g->rambank = v; return; }
    if (a < 0x8000) return;
    if (a < 0xA000) { g->vram[a - 0x8000] = v; return; }
    if (a < 0xC000) { if (g->ramen && g->rambank < 4) g->sram[g->rambank * 0x2000 + a - 0xA000] = v; return; }
    if (a < 0xE000) { g->wram[a - 0xC000] = v; return; }
    if (a < 0xFE00) { g->wram[a - 0xE000] = v; return; }
    if (a < 0xFF00) { if (a < 0xFEA0) g->oam[a - 0xFE00] = v; return; }
    if (a >= 0xFF80) { if (a == 0xFFFF) g->ie = v; else g->hram[a - 0xFF80] = v; return; }
    switch (a) {
    case 0xFF02:
        g->io[2] = v;
        g->s_active = (v & 0x81) == 0x81;      // internal clock only: the Pico never clocks
        g->s_bits = 0; g->s_fallen = 0;
        if (g->s_active) g->s_write = g->t;
        return;
    case 0xFF04: g->div = 0; return;
    case 0xFF40:
        if (!(v & 0x80)) { g->io[0x44] = 0; g->dot = 0; }
        g->io[0x40] = v; return;
    case 0xFF44: return;
    case 0xFF46: for (int i = 0; i < 160; i++) g->oam[i] = rd(g, (v << 8) + i); g->io[0x46] = v; return;
    }
    g->io[a - 0xFF00] = v;
}

static void tick(GB *g, int m) {
    static const int tbit[4] = {512, 8, 32, 128};
    while (m--) {
        uint16_t od = g->div; g->div += 4; g->t += 4;
        if (g->io[7] & 4) {
            int b = tbit[g->io[7] & 3];
            if ((od & b) && !(g->div & b) && ++g->io[5] == 0) { g->io[5] = g->io[6]; g->io[0x0F] |= 4; }
        }
        if ((od & 0xFF) && !(g->div & 0xFF)) {          // 16384 Hz half-bit edges
            g->s_clk ^= 1;
            if (g->s_active) {
                if (!g->s_clk) {                        // falling edge: both sides shift out
                    if (!g->s_fallen) { g->s_fallen = 1; g->s_fall = g->t; g->s_out = g->io[1]; g->ev |= EV_SER_FALL; }
                } else if (g->s_fallen && ++g->s_bits == 8) {   // 8th rising edge: done
                    g->s_rise = g->t; g->s_active = 0;
                    g->io[1] = g->s_in; g->io[2] &= 0x7F; g->io[0x0F] |= 8; g->ev |= EV_SER_DONE;
                }
            }
        }
        if (g->io[0x40] & 0x80) {
            g->dot += 4;
            if (g->dot >= 456) {
                g->dot = 0;
                int ly = (g->io[0x44] + 1) % 154; g->io[0x44] = ly;
                if (ly == 144) { g->io[0x0F] |= 1; g->ev |= EV_VBLANK; if (g->io[0x41] & 0x10) g->io[0x0F] |= 2; }
                if (ly == g->io[0x45] && (g->io[0x41] & 0x40)) g->io[0x0F] |= 2;
            }
        }
    }
}

#define HL ((g->r[rH] << 8) | g->r[rL])
static void setHL(GB *g, uint16_t v) { g->r[rH] = v >> 8; g->r[rL] = v; }
static uint8_t gr(GB *g, int i) { return i == 6 ? rd(g, HL) : g->r[i]; }
static void sr(GB *g, int i, uint8_t v) { if (i == 6) wr(g, HL, v); else g->r[i] = v; }
static uint8_t f8(GB *g) { return rd(g, g->pc++); }
static uint16_t f16(GB *g) { uint8_t l = f8(g); return l | f8(g) << 8; }
static uint16_t grp(GB *g, int p) { return p == 3 ? g->sp : (g->r[p * 2] << 8) | g->r[p * 2 + 1]; }
static void srp(GB *g, int p, uint16_t v) { if (p == 3) g->sp = v; else { g->r[p * 2] = v >> 8; g->r[p * 2 + 1] = v; } }
static void push(GB *g, uint16_t v) { wr(g, --g->sp, v >> 8); wr(g, --g->sp, v); }
static uint16_t pop(GB *g) { uint8_t l = rd(g, g->sp++); return l | rd(g, g->sp++) << 8; }
static int cc(GB *g, int c) { uint8_t f = g->r[rF]; return c == 0 ? !(f & 0x80) : c == 1 ? !!(f & 0x80) : c == 2 ? !(f & 0x10) : !!(f & 0x10); }

static void alu(GB *g, int op, uint8_t v) {
    uint8_t a = g->r[rA], f = 0; int c = (g->r[rF] >> 4) & 1, x;
    switch (op) {
    case 0: case 1: c = op ? c : 0; x = a + v + c; f = ((a & 15) + (v & 15) + c > 15 ? 0x20 : 0) | (x > 255 ? 0x10 : 0); a = x; break;
    case 2: case 3: case 7: c = op == 3 ? c : 0; x = a - v - c; f = 0x40 | ((a & 15) - (v & 15) - c < 0 ? 0x20 : 0) | (x < 0 ? 0x10 : 0);
        if (op == 7) { g->r[rF] = f | ((x & 255) ? 0 : 0x80); return; } a = x; break;
    case 4: a &= v; f = 0x20; break;
    case 5: a ^= v; break;
    case 6: a |= v; break;
    }
    g->r[rA] = a; g->r[rF] = f | (a ? 0 : 0x80);
}

static uint8_t rot(GB *g, int y, uint8_t v) {
    int c = (g->r[rF] >> 4) & 1, o = 0;
    switch (y) {
    case 0: o = v >> 7; v = v << 1 | o; break;
    case 1: o = v & 1; v = v >> 1 | o << 7; break;
    case 2: o = v >> 7; v = v << 1 | c; break;
    case 3: o = v & 1; v = v >> 1 | c << 7; break;
    case 4: o = v >> 7; v <<= 1; break;
    case 5: o = v & 1; v = (v >> 1) | (v & 0x80); break;
    case 6: v = v << 4 | v >> 4; break;
    case 7: o = v & 1; v >>= 1; break;
    }
    g->r[rF] = (v ? 0 : 0x80) | o << 4;
    return v;
}

static const uint8_t cyc[256] = {
    1,3,2,2,1,1,2,1,5,2,2,2,1,1,2,1, 1,3,2,2,1,1,2,1,3,2,2,2,1,1,2,1,
    2,3,2,2,1,1,2,1,2,2,2,2,1,1,2,1, 2,3,2,2,3,3,3,1,2,2,2,2,1,1,2,1,
    1,1,1,1,1,1,2,1,1,1,1,1,1,1,2,1, 1,1,1,1,1,1,2,1,1,1,1,1,1,1,2,1,
    1,1,1,1,1,1,2,1,1,1,1,1,1,1,2,1, 2,2,2,2,2,2,1,2,1,1,1,1,1,1,2,1,
    1,1,1,1,1,1,2,1,1,1,1,1,1,1,2,1, 1,1,1,1,1,1,2,1,1,1,1,1,1,1,2,1,
    1,1,1,1,1,1,2,1,1,1,1,1,1,1,2,1, 1,1,1,1,1,1,2,1,1,1,1,1,1,1,2,1,
    2,3,3,4,3,4,2,4,2,4,3,0,3,6,2,4, 2,3,3,1,3,4,2,4,2,4,3,1,3,1,2,4,
    3,3,2,1,1,4,2,4,4,1,4,1,1,1,2,4, 3,3,2,1,1,4,2,4,3,2,4,1,1,1,2,4 };

static int step(GB *g) {
    uint8_t pend = g->ie & g->io[0x0F] & 0x1F;
    if (g->halted) { if (!pend) return 1; g->halted = 0; }
    if (g->ime && pend) {
        int i = __builtin_ctz(pend);
        g->ime = 0; g->io[0x0F] &= ~(1 << i); push(g, g->pc); g->pc = 0x40 + i * 8; return 5;
    }
    if (g->ei && !--g->ei) g->ime = 1;
    uint8_t op = f8(g); int m = cyc[op], x = op >> 6, y = (op >> 3) & 7, z = op & 7, p = y >> 1, q = y & 1;
    uint8_t *r = g->r; uint16_t w; uint8_t v;
    if (x == 1) { if (op == 0x76) g->halted = 1; else sr(g, y, gr(g, z)); return m; }
    if (x == 2) { alu(g, y, gr(g, z)); return m; }
    if (x == 0) switch (z) {
    case 0:
        if (y == 1) { w = f16(g); wr(g, w, g->sp); wr(g, w + 1, g->sp >> 8); }
        else if (y == 2) g->pc++;
        else if (y >= 3) { int8_t d = f8(g); if (y == 3 || cc(g, y - 4)) { g->pc += d; if (y > 3) m++; } }
        return m;
    case 1:
        if (!q) { w = f16(g); srp(g, p, w); }
        else { uint32_t h = HL, n = grp(g, p), s = h + n; r[rF] = (r[rF] & 0x80) | ((h & 0xFFF) + (n & 0xFFF) > 0xFFF ? 0x20 : 0) | (s > 0xFFFF ? 0x10 : 0); setHL(g, s); }
        return m;
    case 2:
        w = p < 2 ? grp(g, p) : HL;
        if (q) r[rA] = rd(g, w); else wr(g, w, r[rA]);
        if (p == 2) setHL(g, w + 1); if (p == 3) setHL(g, w - 1);
        return m;
    case 3: srp(g, p, grp(g, p) + (q ? -1 : 1)); return m;
    case 4: v = gr(g, y) + 1; sr(g, y, v); r[rF] = (r[rF] & 0x10) | (v ? 0 : 0x80) | ((v & 15) == 0 ? 0x20 : 0); return m;
    case 5: v = gr(g, y) - 1; sr(g, y, v); r[rF] = (r[rF] & 0x10) | 0x40 | (v ? 0 : 0x80) | ((v & 15) == 15 ? 0x20 : 0); return m;
    case 6: v = f8(g); sr(g, y, v); return m;
    case 7:
        if (y < 4) { r[rA] = rot(g, y, r[rA]); r[rF] &= 0x10; }
        else if (y == 4) {
            int a = r[rA], f = r[rF], c = f & 0x10;
            if (!(f & 0x40)) { if (c || a > 0x99) { a += 0x60; c = 0x10; } if ((f & 0x20) || (r[rA] & 15) > 9) a += 6; }
            else { if (c) a -= 0x60; if (f & 0x20) a -= 6; }
            r[rA] = a; r[rF] = (f & 0x40) | c | (r[rA] ? 0 : 0x80);
        }
        else if (y == 5) { r[rA] = ~r[rA]; r[rF] |= 0x60; }
        else if (y == 6) r[rF] = (r[rF] & 0x80) | 0x10;
        else r[rF] = (r[rF] & 0x80) | ((r[rF] ^ 0x10) & 0x10);
        return m;
    }
    switch (z) {
    case 0:
        if (y < 4) { if (cc(g, y)) { g->pc = pop(g); m += 3; } }
        else if (y == 4) wr(g, 0xFF00 | f8(g), r[rA]);
        else if (y == 6) r[rA] = rd(g, 0xFF00 | f8(g));
        else { v = f8(g); w = g->sp + (int8_t)v; r[rF] = ((g->sp & 15) + (v & 15) > 15 ? 0x20 : 0) | ((g->sp & 255) + v > 255 ? 0x10 : 0); if (y == 5) g->sp = w; else setHL(g, w); }
        return m;
    case 1:
        if (!q) { w = pop(g); if (p == 3) { r[rA] = w >> 8; r[rF] = w & 0xF0; } else srp(g, p, w); }
        else if (p == 0) g->pc = pop(g);
        else if (p == 1) { g->pc = pop(g); g->ime = 1; }
        else if (p == 2) g->pc = HL;
        else g->sp = HL;
        return m;
    case 2:
        if (y < 4) { w = f16(g); if (cc(g, y)) { g->pc = w; m++; } }
        else if (y == 4) wr(g, 0xFF00 | r[rC], r[rA]);
        else if (y == 5) wr(g, f16(g), r[rA]);
        else if (y == 6) r[rA] = rd(g, 0xFF00 | r[rC]);
        else r[rA] = rd(g, f16(g));
        return m;
    case 3:
        if (y == 0) g->pc = f16(g);
        else if (y == 1) {
            op = f8(g); x = op >> 6; y = (op >> 3) & 7; z = op & 7; v = gr(g, z);
            m = z == 6 ? (x == 1 ? 3 : 4) : 2;
            if (x == 0) sr(g, z, rot(g, y, v));
            else if (x == 1) r[rF] = (r[rF] & 0x10) | 0x20 | ((v >> y) & 1 ? 0 : 0x80);
            else if (x == 2) sr(g, z, v & ~(1 << y));
            else sr(g, z, v | 1 << y);
        }
        else if (y == 6) { g->ime = 0; g->ei = 0; }
        else if (y == 7) { if (!g->ime) g->ei = 2; }
        return m;
    case 4: if (y < 4) { w = f16(g); if (cc(g, y)) { push(g, g->pc); g->pc = w; m += 3; } } return m;
    case 5:
        if (!q) push(g, p == 3 ? (r[rA] << 8) | r[rF] : grp(g, p));
        else if (p == 0) { w = f16(g); push(g, g->pc); g->pc = w; }
        return m;
    case 6: alu(g, y, f8(g)); return m;
    case 7: push(g, g->pc); g->pc = y * 8; return m;
    }
    return m;
}

GB *gb_new(const uint8_t *rom, int n, const uint8_t *sav, int sn) {
    GB *g = calloc(1, sizeof *g);
    g->rom = malloc(n); memcpy(g->rom, rom, n); g->romsz = n;
    memcpy(g->sram, sav, sn > 0x8000 ? 0x8000 : sn);
    static const uint8_t init[8] = {0x00, 0x13, 0x00, 0xD8, 0x01, 0x4D, 0xB0, 0x01};
    memcpy(g->r, init, 8); g->sp = 0xFFFE; g->pc = 0x100; g->rombank = 1;
    g->io[0x40] = 0x91; g->io[0x47] = 0xFC; g->div = 0xABCC; g->s_in = 0xFF; g->s_clk = 1;
    return g;
}
void gb_free(GB *g) { free(g->rom); free(g); }
int gb_run(GB *g, int tcycles) {                 // run until an event or the budget is used up
    uint64_t end = g->t + tcycles; g->ev = 0;
    while (!g->ev && g->t < end) {
        if (g->nbp && !g->resume)
            for (int i = 0; i < g->nbp; i++)
                if (g->pc == g->bp[i].pc && (g->pc < 0x4000 || g->rombank == g->bp[i].bank)) {
                    g->hit = i; g->resume = 1; return EV_BREAK;
                }
        g->resume = 0;
        if (g->halted && !(g->ie & g->io[0x0F] & 0x1F) && !(g->io[7] & 4)) {    // idle: jump to just before the next edge
            int64_t k = (0x100 - (g->div & 0xFF)) / 4 - 1, left = (int64_t)(end - g->t) / 4 - 1;
            if (g->io[0x40] & 0x80) { int d = (456 - g->dot) / 4 - 1; if (d < k) k = d; }
            if (left < k) k = left;
            if (k > 0) { g->t += 4 * k; g->div += 4 * k; if (g->io[0x40] & 0x80) g->dot += 4 * k; }
        }
        tick(g, step(g));
    }
    return g->ev;
}
void gb_buttons(GB *g, uint8_t b) { g->btn = b; }
void gb_reply(GB *g, uint8_t b) { g->s_in = b; }
uint8_t gb_sent(GB *g) { return g->s_out; }
uint64_t gb_time(GB *g, int which) { return which == 0 ? g->t : which == 1 ? g->s_write : which == 2 ? g->s_fall : g->s_rise; }
uint8_t gb_peek(GB *g, uint16_t a) { return rd(g, a); }
void gb_poke(GB *g, uint16_t a, uint8_t v) { wr(g, a, v); }
void gb_sram(GB *g, uint8_t *out) { memcpy(out, g->sram, 0x8000); }
int gb_pc(GB *g) { return g->pc; }

void gb_break(GB *g, int bank, int pc) { g->bp[g->nbp].bank = bank; g->bp[g->nbp++].pc = pc; }
int gb_hit(GB *g) { return g->hit; }
void gb_read(GB *g, int a, int n, uint8_t *out) { for (int i = 0; i < n; i++) out[i] = rd(g, a + i); }
