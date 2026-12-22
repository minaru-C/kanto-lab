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

const DEPTH = 60; // turns to look ahead
const HEALTH_AT = 32; // the party inside a side: 8 bytes each, HP first
const SIDE = 88;

/// One decision of the AI. MicroPython allocates it as plain bytes.
const Search = extern struct {
    state: State align(8),
    teams: *const Teams align(8),
    n: u32, // choices
    count: u32, // battles played out
    rng: u32,
    turns: u32, // turns played in all of them
    kind0: u8, // what player 0 has to choose
    legal: [15]u8,
    total: [16]f32, // sum of the scores
    tries: [16]u32,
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

/// Play on from here once. 1 if we win, 0 if we lose, in between if nobody has won yet.
fn playOut(s: *Search, ours: Choice) f32 {
    var state = s.state;
    // The real random numbers are on the cable, but looking at them would be cheating.
    const raw: [*]u8 = @ptrCast(&state);
    for (0..9) |i| raw[182 + i] = @intCast(below(&s.rng, 253));
    raw[191] = 0;
    const first = quickPick(&state, .P1, @fromBackingInt(@intCast(s.kind0)), &s.rng) orelse return 0.5;
    var r = turn(&state, s.teams, first, ours);
    s.turns += 1;
    for (0..DEPTH) |_| {
        if (r.type != .None) break;
        const c0 = quickPick(&state, .P1, r.p1, &s.rng) orelse break;
        const c1 = quickPick(&state, .P2, r.p2, &s.rng) orelse break;
        r = turn(&state, s.teams, c0, c1);
        s.turns += 1;
    }
    const lead = health(&state, s.teams, 1) - health(&state, s.teams, 0);
    return switch (r.type) {
        .None => 0.5 + lead / 2,
        .Lose => 0.9 + 0.1 * lead, // player 0 loses. A clear win is better than a narrow one
        else => 0.1 + 0.1 * lead,
    };
}

fn think(s: *Search, battles: u32) void {
    for (0..battles) |_| {
        var best: usize = 0;
        if (s.count < s.n) {
            best = s.count; // try everything once first
        } else {
            const spread = 0.49 * @log(@as(f32, @floatFromInt(s.count)));
            var top: f32 = -1;
            for (0..s.n) |i| { // spend most of the time on the choices that look good
                const tries: f32 = @floatFromInt(s.tries[i]);
                const score = s.total[i] / tries + @sqrt(spread / tries);
                if (score > top) {
                    top = score;
                    best = i;
                }
            }
        }
        s.total[best] += playOut(s, @fromBackingInt(s.legal[best]));
        s.tries[best] += 1;
        s.count += 1;
    }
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
        // version and size of a Search
        0 => return (1 << 16) | @sizeOf(Search),
        // state, teams, choice 0, choice 1 -> result
        1 => return @backingInt(turn(@ptrFromInt(a[0]), @ptrFromInt(a[1]), @fromBackingInt(@as(u8, @intCast(a[2]))), @fromBackingInt(@as(u8, @intCast(a[3]))))),
        // state, player, kind, out (16 bytes) -> how many
        2 => return options(@ptrFromInt(a[0]), @fromBackingInt(@intCast(a[1])), @fromBackingInt(@intCast(a[2])), @ptrFromInt(a[3])),
        // search, state, teams, kind of player 0's choice, legal choices, how many, seed
        3 => {
            const s: *Search = @ptrFromInt(a[0]);
            s.state = @as(*const State, @ptrFromInt(a[1])).*;
            s.teams = @ptrFromInt(a[2]);
            s.kind0 = @intCast(a[3]);
            s.n = @intCast(a[5]);
            for (0..s.n) |i| s.legal[i] = @as([*]const u8, @ptrFromInt(a[4]))[i];
            s.rng = @as(u32, @truncate(a[6])) | 1;
            s.count = 0;
            s.turns = 0;
            s.total = @splat(0);
            s.tries = @splat(0);
            return 0;
        },
        // search, battles to play out -> the choice that looks best so far
        4 => {
            const s: *Search = @ptrFromInt(a[0]);
            think(s, @intCast(a[1]));
            var best: usize = 0;
            for (0..s.n) |i| {
                if (s.tries[i] > s.tries[best]) best = i;
            }
            return s.legal[best];
        },
        // state, teams, *seed, *turns -> fingerprint (for tests)
        5 => return fingerprint(@ptrFromInt(a[0]), @ptrFromInt(a[1]), @ptrFromInt(a[2]), @ptrFromInt(a[3])),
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
