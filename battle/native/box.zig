//! The battle engine and the AI in one small library, the same code on the Pico and on the Mac.
//!
//! Everything goes through one function, box(op, args), because that is all MicroPython needs to call.
//! It keeps nothing between calls: the caller owns the memory.
const std = @import("std");
const pkmn = @import("pkmn");
const builtin = @import("builtin");

const g = pkmn.gen1;
const State = g.State(g.PRNG);
const Teams = g.Teams;
const Choice = pkmn.Choice;
const Result = pkmn.Result;

const DEPTH = 60; // turns to play out before calling it undecided
const PATH = 24; // turns the tree can be deep
const NODES = 1000; // must fit in 10 bits
const LINKS = 2048; // a power of two, about twice NODES
const EXPLORE = 0.25; // higher: try the choices that look worse more often
const HEALTH_AT = 32; // the party inside a side: 8 bytes each, HP first
const ORDER_AT = 80; // party numbers from 1, the one that is out first
const SIDE = 88;

/// A situation after certain choices of both players. The dice differ each time we get there.
/// A player has 10 actions: move 1 to 4, or switch to party number 1 to 6.
const Node = extern struct {
    count: u32,
    tries: [2][10]u16,
    total: [2][10]f32, // sum of the scores, seen from that player
};

/// One decision of the AI. MicroPython allocates it as plain bytes, about 134 KB.
const Search = extern struct {
    state: State align(8),
    teams: *const Teams align(8),
    kinds: [2]u8, // what each player has to choose
    me: u8, // the player we choose for
    n: u8, // our choices
    legal: [16]u8,
    count: u32, // battles played out
    points: u32, // 2 for each one we won, 1 if undecided
    rng: u32,
    turns: u32, // turns played in all of them
    used: u32, // nodes
    hits: [2][6][4][6]f32, // [player][Pokemon][move][target]: usual damage, as a part of the target's HP
    links: [LINKS]u32, // (node * 100 + both actions + 1) << 10 | next node
    nodes: [NODES]Node,
};

fn next(rng: *u32) u32 { // xorshift
    var x = rng.*;
    x ^= x << 13;
    x ^= x >> 17;
    x ^= x << 5;
    rng.* = x;
    return x;
}

fn below(rng: *u32, n: u32) u32 {
    return @intCast((@as(u64, next(rng)) * n) >> 32);
}

fn options(state: *const State, player: pkmn.Player, kind: Choice.Type, out: *[16]Choice) u8 {
    return state.choices(player, kind, out);
}

/// Mostly attack, switch now and then.
fn quickPick(state: *const State, player: pkmn.Player, kind: Choice.Type, rng: *u32) ?Choice {
    var out: [16]Choice = undefined;
    const n = options(state, player, kind, &out);
    if (n <= 1) return if (n == 0) null else out[0];
    var moves: [16]Choice = undefined;
    var m: u32 = 0;
    for (out[0..n]) |c| {
        if (c.type == .Move) {
            moves[m] = c;
            m += 1;
        }
    }
    if (m > 0 and below(rng, 10) != 0) return moves[below(rng, m)];
    return out[below(rng, n)];
}

/// How much of its HP a team has left, from 0 to 1.
fn health(state: *const State, teams: *const Teams, player: usize) f32 {
    const raw: [*]const u8 = @ptrCast(state);
    const sets: [*]const u8 = @ptrCast(teams);
    var now: u32 = 0;
    var full: u32 = 0;
    for (0..6) |i| {
        const k = SIDE * player + HEALTH_AT + 8 * i;
        now += @as(u32, raw[k]) | (@as(u32, raw[k + 1]) << 8);
        const t = 108 * player + 18 * i;
        full += @as(u32, sets[t]) | (@as(u32, sets[t + 1]) << 8);
    }
    return @as(f32, @floatFromInt(now)) / @as(f32, @floatFromInt(@max(full, 1)));
}

fn turn(state: *State, teams: *const Teams, c0: Choice, c1: Choice) Result {
    return state.update(teams, c0, c1, &g.NULL) catch unreachable;
}

fn word(p: anytype, at: usize) u32 {
    const raw: [*]const u8 = @ptrCast(p);
    return @as(u32, raw[at]) | (@as(u32, raw[at + 1]) << 8);
}

fn byte(p: anytype, at: usize) u8 {
    return @as([*]const u8, @ptrCast(p))[at];
}

fn number(x: anytype) f32 {
    return @floatFromInt(x);
}

/// Work out how hard every move hits every Pokemon on the other side. Misses count, critical hits do not.
fn measure(s: *Search) void {
    for (0..2) |p| for (0..6) |a| for (0..4) |k| for (0..6) |d| {
        const us = 108 * p + 18 * a;
        const them = 108 * (1 - p) + 18 * d;
        const full = word(s.teams, them);
        const id = byte(s.teams, us + 10 + k);
        const out = &s.hits[p][a][k][d];
        out.* = 0;
        if (id == 0 or full == 0 or word(s.teams, us) == 0) continue;
        const m = g.Move.get(@fromBackingInt(id));
        const level = number(byte(s.teams, us + 16));
        const types = byte(s.teams, them + 15);
        var fits = number(@backingInt(m.type.effectiveness(@fromBackingInt(@as(u4, @truncate(types)))))) / 10;
        if ((types & 15) != (types >> 4))
            fits *= number(@backingInt(m.type.effectiveness(@fromBackingInt(@as(u4, @truncate(types >> 4)))))) / 10;
        var hurt: f32 = 0;
        switch (m.effect) {
            .SpecialDamage => hurt = level * 0.8,
            .SuperFang => hurt = number(full) / 3,
            .OHKO => hurt = if (fits > 0 and word(s.teams, us + 6) >= word(s.teams, them + 6)) number(full) else 0,
            else => {
                if (m.bp <= 1) continue;
                const special = m.type.special();
                const attack = number(word(s.teams, us + @as(usize, if (special) 8 else 2)));
                var defense = number(@max(1, word(s.teams, them + @as(usize, if (special) 8 else 4))));
                if (m.effect == .Explode) defense /= 2;
                hurt = ((level * 2 / 5 + 2) * number(m.bp) * attack / defense / 50 + 2) * fits;
                const own = byte(s.teams, us + 15);
                const t: u8 = @backingInt(m.type);
                if ((own & 15) == t or (own >> 4) == t) hurt *= 1.5;
                if (m.effect == .MultiHit) hurt *= 3;
                if (m.effect == .DoubleHit or m.effect == .Twineedle) hurt *= 2;
            },
        }
        out.* = hurt * 0.925 / number(full) * number(m.accuracy) / 255;
    };
}

/// A player in our imagination: one time in three the move that hits hardest, otherwise quickPick.
fn imagine(s: *Search, state: *const State, p: usize, kind: Choice.Type) ?Choice {
    const player: pkmn.Player = if (p == 0) .P1 else .P2;
    if (kind == .Move and below(&s.rng, 3) == 0) {
        var out: [16]Choice = undefined;
        const n = options(state, player, kind, &out);
        const hits = &s.hits[p][byte(state, SIDE * p + ORDER_AT) - 1];
        const target = byte(state, SIDE * (1 - p) + ORDER_AT) - 1;
        var best: ?Choice = null;
        var top: f32 = 0.03;
        for (out[0..n]) |c| {
            if (c.type != .Move or c.data == 0) continue;
            const hurt = hits[c.data - 1][target];
            if (hurt > top) {
                top = hurt;
                best = c;
            }
        }
        if (best != null) return best;
    }
    return quickPick(state, player, kind, &s.rng);
}

/// Play on to the end. 1 if player 1 wins, 0 if player 0 does, in between if nobody has won yet.
fn playOut(s: *Search, state: *State, so_far: Result) f32 {
    var r = so_far;
    for (0..DEPTH) |_| {
        if (r.type != .None) break;
        const c0 = imagine(s, state, 0, r.p1) orelse break;
        const c1 = imagine(s, state, 1, r.p2) orelse break;
        r = turn(state, s.teams, c0, c1);
        s.turns += 1;
    }
    const lead = health(state, s.teams, 1) - health(state, s.teams, 0);
    return switch (r.type) { // a clear win is better than a narrow one
        .None => 0.5 + lead / 2,
        .Lose => 0.9 + 0.1 * lead, // player 0 loses
        else => 0.1 + 0.1 * lead,
    };
}

fn action(state: *const State, p: usize, c: Choice) u8 {
    return switch (c.type) {
        .Pass => 0,
        .Move => @max(c.data, 1) - 1,
        .Switch => 3 + byte(state, SIDE * p + ORDER_AT + c.data - 1),
    };
}

/// The choice that did best so far, or one we know too little about.
fn promising(s: *Search, node: *const Node, state: *const State, p: usize, out: []const Choice) Choice {
    const spread = EXPLORE * @log(number(node.count + 1));
    var best = out[0];
    var top: f32 = -1;
    var ties: u32 = 0;
    for (out) |c| {
        const a = action(state, p, c);
        const tries = number(node.tries[p][a]);
        const score = if (tries == 0) 1000 else node.total[p][a] / tries + @sqrt(spread / tries);
        if (score > top) {
            top = score;
            best = c;
            ties = 1;
        } else if (score == top) {
            ties += 1;
            if (below(&s.rng, ties) == 0) best = c;
        }
    }
    return best;
}

/// The node after both actions, or null if this is the first time. Then it gets one, if there is room.
fn follow(s: *Search, at: u32, a0: u32, a1: u32) ?u32 {
    const key = at * 100 + a0 * 10 + a1 + 1;
    var i = (key *% 2654435761) >> 21;
    while (s.links[i] != 0) : (i = (i + 1) % LINKS) {
        if ((s.links[i] >> 10) == key) return s.links[i] & 1023;
    }
    if (s.used < NODES) {
        s.links[i] = (key << 10) | s.used;
        s.nodes[s.used] = std.mem.zeroes(Node);
        s.used += 1;
    }
    return null;
}

/// Take one of a player's choices, as often as their habits say.
fn usual(s: *Search, habits: *const [10]u16, state: *const State, p: usize, out: []const Choice) Choice {
    var sum: u32 = 0;
    for (out) |c| sum += habits[action(state, p, c)];
    var left = below(&s.rng, @max(1, sum));
    for (out) |c| {
        const share = habits[action(state, p, c)];
        if (left < share) return c;
        left -= share;
    }
    return out[0];
}

/// Play the battle out `battles` times. Both players learn from it: each turn of the tree they take what
/// has worked best for them against the other one. Below the tree they play as in imagine().
/// With habits, the other player's first choice follows those, so it is no answer to what we can choose here.
fn think(s: *Search, battles: u32, habits: ?*const [10]u16) void {
    for (0..battles) |_| playOnce(s, habits);
}

fn playOnce(s: *Search, habits: ?*const [10]u16) void {
    var state = s.state;
    // The real random numbers are on the cable, but looking at them would be cheating.
    const raw: [*]u8 = @ptrCast(&state);
    for (0..9) |i| raw[182 + i] = @intCast(below(&s.rng, 253));
    raw[191] = 0;

    var path: [PATH]struct { node: u32, a: [2]u8 } = undefined;
    var depth: usize = 0;
    var at: u32 = 0;
    var r: Result = .{ .p1 = @fromBackingInt(@as(u2, @intCast(s.kinds[0]))), .p2 = @fromBackingInt(@as(u2, @intCast(s.kinds[1]))) };
    while (depth < PATH) {
        var out: [2][16]Choice = undefined;
        var n = [2]u8{ options(&state, .P1, r.p1, &out[0]), options(&state, .P2, r.p2, &out[1]) };
        if (depth == 0) {
            n[s.me] = s.n;
            for (0..s.n) |i| out[s.me][i] = @fromBackingInt(s.legal[i]);
        }
        if (n[0] == 0 or n[1] == 0) break;
        const node = &s.nodes[at];
        var c0 = promising(s, node, &state, 0, out[0][0..n[0]]);
        var c1 = promising(s, node, &state, 1, out[1][0..n[1]]);
        if (depth == 0) if (habits) |h| {
            const other = usual(s, h, &state, 1 - s.me, out[1 - s.me][0..n[1 - s.me]]);
            if (s.me == 0) c1 = other else c0 = other;
        };
        const a = [2]u8{ action(&state, 0, c0), action(&state, 1, c1) };
        path[depth] = .{ .node = at, .a = a };
        depth += 1;
        r = turn(&state, s.teams, c0, c1);
        s.turns += 1;
        if (r.type != .None) break;
        at = follow(s, at, a[0], a[1]) orelse break;
    }
    const score = playOut(s, &state, r);
    const ours = if (s.me == 1) score else 1 - score;
    s.points += if (ours >= 0.9) 2 else if (ours > 0.1) 1 else 0;
    for (path[0..depth]) |step| {
        const node = &s.nodes[step.node];
        node.count += 1;
        for (0..2) |p| {
            node.tries[p][step.a[p]] += 1;
            node.total[p][step.a[p]] += if (p == 1) score else 1 - score;
        }
    }
    s.count += 1;
}

/// Play a whole battle with dice from `rng` and return a fingerprint of every state on the way.
fn fingerprint(state: *State, teams: *const Teams, rng: *u32, turns: *u32) u32 {
    var hash: u32 = 2166136261;
    var c0: Choice = .{};
    var c1: Choice = .{};
    for (0..500) |_| {
        const r = turn(state, teams, c0, c1);
        turns.* += 1;
        for (@as([*]const u8, @ptrCast(state))[0..192]) |b| hash = (hash ^ b) *% 16777619;
        hash = (hash ^ @backingInt(r)) *% 16777619;
        if (r.type != .None) break;
        c0 = quickPick(state, .P1, r.p1, rng) orelse break;
        c1 = quickPick(state, .P2, r.p2, rng) orelse break;
    }
    return hash;
}

pub fn box(op: usize, a: [*]usize) callconv(.c) usize {
    switch (op) {
        // size of a Search
        0 => return @sizeOf(Search),
        // state, teams, choice 0, choice 1 -> result
        1 => return @backingInt(turn(@ptrFromInt(a[0]), @ptrFromInt(a[1]), @fromBackingInt(@as(u8, @intCast(a[2]))), @fromBackingInt(@as(u8, @intCast(a[3]))))),
        // state, player, kind, out (16 bytes) -> how many
        2 => return options(@ptrFromInt(a[0]), @fromBackingInt(@intCast(a[1])), @fromBackingInt(@intCast(a[2])), @ptrFromInt(a[3])),
        // search, state, teams, kind 0 | kind 1 << 2 | player to choose for << 4, their legal choices, how many, seed
        3 => {
            const s: *Search = @ptrFromInt(a[0]);
            s.state = @as(*const State, @ptrFromInt(a[1])).*;
            s.teams = @ptrFromInt(a[2]);
            s.kinds = .{ @intCast(a[3] & 3), @intCast((a[3] >> 2) & 3) };
            s.me = @intCast((a[3] >> 4) & 1);
            s.n = @intCast(a[5]);
            for (0..s.n) |i| s.legal[i] = @as([*]const u8, @ptrFromInt(a[4]))[i];
            s.rng = @as(u32, @truncate(a[6])) | 1;
            s.count = 0;
            s.points = 0;
            s.turns = 0;
            s.used = 1;
            s.nodes[0] = std.mem.zeroes(Node);
            @memset(&s.links, 0);
            measure(s);
            return 0;
        },
        // search, battles to play out (at most 60,000 in all) -> the choice that looks best so far
        4 => {
            const s: *Search = @ptrFromInt(a[0]);
            think(s, @intCast(a[1]), null);
            var best: usize = 0;
            var most: u32 = 0;
            for (0..s.n) |i| {
                const tries = s.nodes[0].tries[s.me][action(&s.state, s.me, @fromBackingInt(s.legal[i]))];
                if (tries > most) {
                    most = tries;
                    best = i;
                }
            }
            return s.legal[best];
        },
        // state, teams, *seed, *turns -> fingerprint (for tests)
        5 => return fingerprint(@ptrFromInt(a[0]), @ptrFromInt(a[1]), @ptrFromInt(a[2]), @ptrFromInt(a[3])),
        // search, out (20 bytes): how often the other player took each action, their habits
        6 => {
            const s: *const Search = @ptrFromInt(a[0]);
            @as(*align(1) [10]u16, @ptrFromInt(a[1])).* = s.nodes[0].tries[1 - s.me];
            return 0;
        },
        // search, battles, habits of the other player -> how many of 10,000 battles we win
        7 => {
            const s: *Search = @ptrFromInt(a[0]);
            const habits = @as(*align(1) const [10]u16, @ptrFromInt(a[2])).*;
            think(s, @intCast(a[1]), &habits);
            return s.points * 5000 / @max(1, s.count);
        },
        else => return 0,
    }
}

comptime {
    if (builtin.os.tag == .freestanding) {
        @export(&box, .{ .name = "box", .section = ".entry" });
    } else {
        @export(&box, .{ .name = "box" });
    }
}

pub const panic = std.debug.no_panic;
