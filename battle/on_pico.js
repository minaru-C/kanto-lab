// What kanto_lab_UI.py does on a computer, in the browser: for the page that the Pico serves by itself (pico/web.py).
//
// make_page.py puts this in front of the page's own script, after DATA (Pokemon, moves, trainers) and WASM (the battle
// engine). The parts are named after the Python files they follow. page_test.py compares the two.
'use strict';
const kantoLab = (() => {
const NAME_LEN = 11, MONS = 19, BLOCK_LEN = 415, STATS_OF = ['HP', 'attack', 'defense', 'speed', 'special'];
const hex = bytes => Array.from(bytes, b => b.toString(16).padStart(2, '0')).join('');
const unhex = text => Uint8Array.from({length: text.length / 2}, (_, i) => parseInt(text.slice(2 * i, 2 * i + 2), 16));
const refuse = why => { throw new Error(why); };
const word = (b, i) => b[i] << 8 | b[i + 1];
const words = name => name.replaceAll('_', ' ');
const byName = (a, b) => a < b ? -1 : a > b ? 1 : 0;
const dice = n => Math.floor(Math.random() * n);

const MOVES = DATA.moves.map(([name]) => name), ID = Object.fromEntries(MOVES.map((name, id) => [name, id]));      // number 0 is no move
const BY_NUMBER = Object.fromEntries(Object.entries(DATA.base).map(([name, b]) => [b[0], name]));
const LETTERS = Object.fromEntries(Object.entries(DATA.letters).map(([letter, byte]) => [byte, letter]));
const ALL_MOVES = MOVES.slice(1).sort(byName), OURS = ALL_MOVES.filter(m => !(ID[m] in DATA.notForUs));

// ---- legal.py ----

const LEGAL = Object.fromEntries(Object.entries(DATA.legal).map(([name, [from, at, starts, levels, machines]]) =>
  [name, {from, at, starts: starts.map(([level, moves]) => [level, moves.map(m => MOVES[m])]), levels: levels.map(([level, m]) => [level, MOVES[m]]), machines: machines.map(m => MOVES[m])}]));
const family = name => [...(LEGAL[name].from ? family(LEGAL[name].from) : []), name];
const reached = new Map(), lowests = {};

function reach(name, level, wanted) {        // the largest parts of the wanted moves it can know. Each part is a number with a bit for every move
  const key = name + level + wanted;
  if (reached.has(key)) return reached.get(key);
  const bits = moves => moves.reduce((all, m) => wanted.includes(m) ? all | 1 << wanted.indexOf(m) : all, 0);
  const stages = family(name).map(n => LEGAL[n]), lives = new Set();
  const learned = stages.map(stage => { const by = new Map(); for (const [at, m] of stage.levels) if (wanted.includes(m)) by.set(at, by.get(at) | bits([m])); return by; });
  const news = [level, ...stages.map(s => s.at), ...learned.flatMap(by => [...by.keys()])];
  stages.forEach((stage, first) => {
    const taught = bits(stages.slice(first).flatMap(s => s.machines));
    for (const [start, moves] of stage.starts) {
      if (start > level) continue;
      let nowAt = new Set([first << 8 | bits(moves)]);
      for (const now of [...new Set([...news, start, start + 1])].filter(at => start <= at && at <= level).sort((a, b) => a - b)) {
        const after = new Set();
        for (const life of nowAt) {
          let s = life >> 8, known = life & 255, grown = now > start;     // it reached this level with us, and did not start there
          if (grown) known |= learned[s].get(now);
          after.add(s << 8 | known);
          while (s + 1 < stages.length) {
            const needs = stages[s + 1].at;                               // 0 for a stone or a trade
            if (needs && (!grown || now < needs)) break;
            grown = grown && !needs;                                      // one evolution per level, but a stone works any time
            s++;
            known |= learned[s].get(now);
            after.add(s << 8 | known);
          }
        }
        nowAt = after;
      }
      for (const life of nowAt) if (life >> 8 === stages.length - 1) lives.add(life & 255 | taught);
    }
  });
  const best = [...lives].filter(k => ![...lives].some(other => other !== k && (other & k) === k));
  reached.set(key, best);
  return best;
}
const canKnow = (name, level, moves) => { const known = [...new Set(moves)]; return reach(name, level, known).includes((1 << known.length) - 1); };
function lowest(name) {
  for (let level = 2; !lowests[name]; level++) if (reach(name, level, []).length) lowests[name] = level;
  return lowests[name];
}
function problem(name, level, moves) {       // what is impossible about it, or nothing
  if (!LEGAL[name]) return name + ' is not a Pokemon';
  if (level < lowest(name) || level > 100) return `${name} cannot be level ${level}, only ${lowest(name)} to 100`;
  const never = moves.filter(m => !canKnow(name, level, [m]));
  if (never.length) return `${name} cannot know ${never.join(' or ')} at level ${level}`;
  if (new Set(moves).size < moves.length) return name + ' knows a move twice';
  if (!canKnow(name, level, moves)) return `${name} cannot know ${moves.join(', ')} together at level ${level}`;
}
function fit(name, level, moves = [], among = OURS) {
  const stages = family(name).map(n => LEGAL[n]), picked = [];
  const learned = [...stages.flatMap(s => s.starts.flatMap(([, known]) => known)), ...stages.flatMap(s => s.levels).sort((a, b) => a[0] - b[0]).map(([, m]) => m)];
  for (const m of [...moves, ...learned.reverse()])
    if (picked.length < 4 && among.includes(m) && !picked.includes(m) && canKnow(name, level, [...picked, m])) picked.push(m);
  return picked;
}
function movesAt(name, level, among) {       // [all it can know at this level, up to four that suit it]
  if (!LEGAL[name] || !(level >= 2 && level <= 100)) refuse('there is no such Pokemon');
  if (among === ALL_MOVES) level = Math.max(level, lowest(name));
  return [among.filter(m => canKnow(name, level, [m])), fit(name, level, [], among)];
}

// ---- trade_builder.py, opponents.py and lab.py: Pokemon and teams as the game has them ----

function experience(growth, level) {         // growth: medium fast, medium slow, fast, slow
  const cube = level ** 3;
  return level === 1 ? 0 : Math.trunc([cube, 6 / 5 * cube - 15 * level ** 2 + 100 * level - 140, 4 / 5 * cube, 5 / 4 * cube][growth]);
}
function monBlock(name, moves, number, trained, dvs, level) {     // trained: stat experience. dvs: attack, defense, speed, special
  const [id, type1, type2, rate, growth, ...base] = DATA.base[name], b = new Uint8Array(44), put = (at, n) => { b[at] = n >> 8; b[at + 1] = n; };
  const exp = experience(growth, level), known = [0, 1, 2, 3].map(i => moves[i] ? ID[moves[i]] : 0);
  const all = [dvs.reduce((hp, dv) => hp << 1 | dv & 1, 0), ...dvs], bonus = Math.min(Math.ceil(Math.sqrt(trained)), 255) >> 2;
  b.set([id, 0, 0, level, 0, type1, type2, rate, ...known]);
  put(12, number);
  b.set([exp >> 16, exp >> 8, exp], 14);
  for (let i = 0; i < 5; i++) put(17 + 2 * i, trained);
  b.set([dvs[0] << 4 | dvs[1], dvs[2] << 4 | dvs[3], ...known.map(m => DATA.moves[m][1]), level], 27);
  base.forEach((stat, i) => put(34 + 2 * i, Math.floor(((stat + all[i]) * 2 + bonus) * level / 100) + (i ? 5 : level + 10)));
  put(1, word(b, 34));
  return b;
}
const letters = text => { const b = new Uint8Array(NAME_LEN).fill(0x50); b.set(Array.from(text, c => DATA.letters[c])); return b; };
const nicknameOf = name => letters(name.replace('. ', '.').toUpperCase());
function text(bytes) {
  const end = bytes.indexOf(0x50);
  return Array.from(end < 0 ? bytes : bytes.slice(0, end), b => LETTERS[b] || '?').join('');
}
function party(trainer, mons, names, species, fill, blank) {       // the 415 bytes. fill, blank: what goes in the empty places
  const b = new Uint8Array(BLOCK_LEN), n = mons.length;
  b.fill(0x50, MONS + 264);
  b.set(trainer); b[NAME_LEN] = n; b.fill(fill, NAME_LEN + 1, MONS); b.set([...species, 0xFF], NAME_LEN + 1);
  mons.forEach((mon, i) => { b.set(mon, MONS + 44 * i); b.set(trainer, MONS + 264 + NAME_LEN * i); b.set(names[i], MONS + 330 + NAME_LEN * i); });
  return b;
}
const partyOf = block => Array.from({length: block[NAME_LEN]}, (_, i) => block.slice(MONS + 44 * i, MONS + 44 * i + 44));
const trainerOf = block => text(block.slice(0, NAME_LEN));
const nickname = (block, i) => text(block.slice(MONS + 330 + i * NAME_LEN, MONS + 341 + i * NAME_LEN));
function checkName(name, whose) {
  if (typeof name !== 'string' || !name.length || name.length > 10 || ![...name].every(c => c in DATA.letters)) refuse(whose + ' name has 1 to 10 letters that the game knows');
  if (name.includes('8')) refuse('names cannot contain an 8: the link cable uses that byte for \'no data\'');
}

function quality(stats, name, level, roll) {
  const growth = DATA.base[name][4];
  if (stats === 'max') return [Math.min(65535, DATA.vitamins + (level < 100 ? experience(growth, level + 1) - 1 - experience(growth, lowest(name)) : 65535)), [15, 15, 15, 15]];
  if (stats === 'trainer') return [0, [9, 8, 8, 8]];
  return [stats === 'trained' ? DATA.vitamins : 0, [0, 0, 0, 0].map(() => roll(16))];
}
function buildTeam(team, name, stats = 'trainer', roll = dice) {
  if (!team.length || team.length > 6) refuse('a team has 1 to 6 Pokemon');
  const mons = team.map(([who, level, moves]) => {
    const wrong = problem(who, level, moves);
    if (wrong) refuse(wrong);
    return monBlock(who, moves, 1, ...quality(stats, who, level, roll), level);
  });
  return party(letters(name), mons, team.map(([who]) => nicknameOf(who)), mons.map(mon => mon[0]), 0);
}
const even = x => { const n = Math.floor(x), rest = x - n; return rest > 0.5 || rest === 0.5 && n % 2 ? n + 1 : n; };      // round() in Python
function scaled(team, level) {
  team = team.filter(([who]) => Math.min(...family(who).map(lowest)) <= level);
  if (!team.length) refuse('none of these Pokemon can have such a low level');
  const top = Math.max(...team.map(mon => mon[1]));
  return team.map(([who, own, moves]) => {
    let now = Math.max(2, even(own * level / top));
    const stages = family(who), young = stages.filter(stage => lowest(stage) <= now);
    who = young.length ? young[young.length - 1] : stages.reduce((a, b) => lowest(b) < lowest(a) ? b : a);
    if (!young.length) now = lowest(who);
    return [who, now, fit(who, now, moves)];
  });
}
const lowestLevel = team => Math.min(...team.flatMap(([who]) => family(who).map(lowest)));
function checkTeam(block) {
  for (const mon of partyOf(block)) for (const m of mon.slice(8, 12)) if (m in DATA.notForUs) refuse('our team cannot have ' + DATA.notForUs[m]);
  return block;
}
const impossible = block => partyOf(block).map(mon => problem(BY_NUMBER[mon[0]] || 'MissingNo.', mon[33], Array.from(mon.slice(8, 12)).filter(m => m).map(m => MOVES[m] || '?')))
  .filter(Boolean).map(words);

function crc32(bytes) {
  let crc = -1;
  for (const b of bytes) { crc ^= b; for (let i = 0; i < 8; i++) crc = crc >>> 1 ^ (crc & 1 ? 0xEDB88320 : 0); }
  return ~crc >>> 0;
}
function gauntletFile(level, skill, stats = 'trainer') {     // team_store.gauntlet()
  const low = Math.max(...DATA.gauntlet.map(who => lowestLevel(DATA.trainers[who][1])));
  if (level && level < low) refuse('the lowest level for the gauntlet is ' + low);
  let seed = 1;                              // the same settings always give the same file
  const roll = n => { seed = seed * 48271 % 2147483647; return seed % n; };
  const rest = [DATA.gauntlet.length, DATA.four];
  for (const who of DATA.gauntlet) {
    const [usual, team] = DATA.trainers[who], think = DATA.skills[skill || usual];
    rest.push(think & 255, think >> 8, ...buildTeam(level ? scaled(team, level) : team, who.toUpperCase(), stats, roll));
  }
  const crc = crc32(rest);
  return Uint8Array.from([...'KLG1'].map(c => c.charCodeAt(0)).concat([crc, crc >>> 8, crc >>> 16, crc >>> 24], rest));
}

// ---- trading.py ----

const whole = (n, low, high) => Number.isInteger(n) && low <= n && n <= high;
function buildOffer({pokemon, level, moves, trainer, number, dvs, training}) {
  if (!DATA.base[pokemon]) refuse('there is no such Pokemon');
  if (!whole(level, 2, 100)) refuse('the level goes from 2 to 100');
  if (!Array.isArray(moves) || !moves.length || moves.length > 4 || !moves.every(m => ALL_MOVES.includes(m)) || new Set(moves).size < moves.length) refuse('it needs 1 to 4 different moves');
  checkName(trainer, 'the trainer\'s');
  if (!whole(number, 0, 65535)) refuse('the trainer\'s ID number goes from 0 to 65535');
  if (!(training in DATA.training)) refuse('there is no such training');
  dvs = dvs === 'random' ? [16, 16, 16, 16].map(dice) : DATA.dvs[dvs] || dvs;
  if (!Array.isArray(dvs) || dvs.length !== 4 || !dvs.every(dv => whole(dv, 0, 15))) refuse('the DVs are four numbers from 0 to 15');
  const mon = monBlock(pokemon, moves, number, DATA.training[training], dvs, level);
  return party(letters(trainer), [mon], [nicknameOf(pokemon)], [mon[0]], 0xFF);
}
function readOffer(block) {
  const mon = partyOf(block)[0], pokemon = BY_NUMBER[mon[0]] || '?', level = mon[33], moves = Array.from(mon.slice(8, 12)).filter(m => m && MOVES[m]).map(m => MOVES[m]);
  return {pokemon, level, moves, trainer: text(block.slice(MONS + 264, MONS + 275)), number: word(mon, 12), dvs: [mon[27] >> 4, mon[27] & 15, mon[28] >> 4, mon[28] & 15],
    training: (Object.entries(DATA.training).find(([, exp]) => exp === word(mon, 17)) || ['none'])[0], stats: [34, 36, 38, 40, 42].map(i => word(mon, i)),
    impossible: words(problem(pokemon, level, moves) || '')};
}
class Party {                                // the player's Pokemon, from what the Game Boy sent when it sat down
  constructor(raw) { const block = split(raw)[1]; this.mons = partyOf(block).map((mon, i) => ({name: nickname(block, i), level: mon[33], same: nickname(block, i) + hex(mon)})); }
  names() { return this.mons.map(m => [m.name, m.level]); }
  trade(after) {                             // [given, got], or nothing if this is not the same party with one trade
    const now = after.mons.slice(0, -1).map(m => m.same).join();
    const i = this.mons.findIndex((_, i) => this.mons.filter((_, k) => k !== i).map(m => m.same).join() === now);
    return i < 0 || after.mons.length !== this.mons.length ? null : [this.names()[i], after.names().pop()];
  }
}

// ---- gen1_duel.py and the engine ----

const PASS = 0, MOVE = 1, SWITCH = 2, NONE = 0, WIN = 1, LOSE = 2, TIE = 3, RUN = 15, FD = 0xFD, FF = 0xFF;
const POKEDEX = unhex(DATA.pokedex);

function split(raw) {                        // [random numbers, the player's 415 bytes]
  const rng = [], block = [], patch = [];
  let part = rng, n = 0;
  for (const b of raw) {
    if (part.length || b !== FD) part.push(b);
    if (part === rng) { if (b !== FD) n = 1; else if (n) { part = block; n = 0; } }
    else if (part === block) { if (b === FD && n >= BLOCK_LEN + 3) { part = patch; n = 1; } else if (n || b !== FD) n++; }
    else if (n++ > 200) break;
  }
  if (rng.length < 10 || block.length < BLOCK_LEN || patch.filter(b => b === FF).length < 2) refuse('the parties did not arrive complete');
  let base = MONS;                           // put back the 0xFE bytes, which cannot be sent as they are
  for (const b of patch) {
    if (b === FF) { if (base !== MONS) break; base += 252; }
    else if (b && b !== FD) block[base + b - 1] = 0xFE;
  }
  return [Uint8Array.from(rng.slice(0, 10)), Uint8Array.from(block.slice(0, BLOCK_LEN))];
}

class Engine {                               // box.zig as WebAssembly
  constructor({box, memory, __heap_base}) {
    memory.grow(5);
    let end = __heap_base.value;
    const room = n => { const at = end + 15 & ~15; end = at + n; return at; };
    const args = room(32), at = {state: room(192), teams: room(216), small: room(32), search: 0}, all = new Uint8Array(memory.buffer), list = new Uint32Array(memory.buffer, args, 8);
    const call = (op, ...values) => { list.set(values); return box(op, args) >>> 0; };
    at.search = room(call(0));
    const put = b => { all.set(b.state, at.state); all.set(b.teams, at.teams); };
    this.update = (b, c0, c1) => { put(b); const r = call(1, at.state, at.teams, c0, c1); b.state = all.slice(at.state, at.state + 192); return [r & 15, r >> 4 & 3, r >> 6 & 3]; };
    this.choices = (b, player, kind) => { put(b); const n = call(2, at.state, player, kind, at.small); return Array.from(all.slice(at.small, at.small + n)); };
    this.start = (b, kinds, options) => { put(b); all.set(options, at.small); call(3, at.search, at.state, at.teams, kinds, at.small, options.length, 1); };
    this.habits = battles => { call(4, at.search, battles); call(6, at.search, at.small); return all.slice(at.small, at.small + 20); };
    this.chance = (battles, habits) => { all.set(habits, at.small); return call(7, at.search, battles, at.small) / 100; };
  }
}

class Duel {                                 // keeps the engine in step with the game
  constructor(engine, rng, theirs, ours) {
    const teams = new Uint8Array(216), state = new Uint8Array(192);
    [theirs, ours].forEach((mons, p) => mons.forEach((m, i) => {
      const t = 108 * p + 18 * i, s = 88 * p + 32 + 8 * i;
      for (let k = 0; k < 5; k++) { teams[t + 2 * k] = m[35 + 2 * k]; teams[t + 2 * k + 1] = m[34 + 2 * k]; }
      teams.set(m.slice(8, 12), t + 10);
      teams[t + 14] = POKEDEX[m[0] - 1]; teams[t + 15] = DATA.types.indexOf(m[5]) | DATA.types.indexOf(m[6]) << 4; teams[t + 16] = m[33];
      state.set([m[2], m[1], ...m.slice(29, 33), m[4]], s);
      state[88 * p + 80 + i] = i + 1;
    }));
    state.set(rng.slice(0, 9), 182);
    this.engine = engine; this.battle = {state, teams}; this.log = []; this.ran = 0;
    this.next(engine.update(this.battle, 0, 0));
  }
  next([result, kind0, kind1]) { Object.assign(this, {result, kinds: [kind0, kind1], swaps: kind0 === SWITCH && kind1 === SWITCH ? 2 : 1}); }
  get over() { return this.result !== NONE || this.ran > 0; }
  order(player) { return this.battle.state.slice(88 * player + 80, 88 * player + 86); }
  decode(player, n) {                        // the engine's version of a choice from the cable
    const kind = this.kinds[player];
    if (kind === PASS) return 0;
    const legal = this.engine.choices(this.battle, player, kind);
    let c;
    if (n >= 4 && n < 10) c = SWITCH | this.order(player).indexOf(n - 3) + 1 << 2;
    else { c = MOVE | (n < 4 ? n + 1 : 0) << 2; if (!legal.includes(c)) c = MOVE; }
    if (!legal.includes(c)) refuse('the page is out of step with the game');
    return c;
  }
  swapped(theirs, ours) {
    if (this.ran) return;
    if (this.over) refuse('the game sent a choice after the end');
    if (theirs === RUN || ours === RUN) { this.ran = theirs === RUN ? 1 : 2; return; }
    if (--this.swaps === 0) {
      const pair = [this.decode(0, theirs), this.decode(1, ours)];
      this.log.push(pair);
      this.next(this.engine.update(this.battle, ...pair));
    }
  }
}

// ---- lab.py: telling a battle, and review.py: looking back at it ----

function fighter(blocks, b, player) {
  const raw = b.state, i = raw[88 * player + 80] - 1, m = 88 * player + 32 + 8 * i, s = 108 * player + 18 * i, st = raw[m + 6];
  return {name: nickname(blocks[player], i), level: b.teams[s + 16], hp: raw[m] | raw[m + 1] << 8, full: b.teams[s] | b.teams[s + 1] << 8,
    status: st & 7 ? 'asleep' : st & 8 ? 'poisoned' : st & 16 ? 'burned' : st & 32 ? 'frozen' : st & 64 ? 'paralyzed' : ''};
}
const left = (blocks, b, player) => partyOf(blocks[player]).map((_, i) => !!(b.state[88 * player + 32 + 8 * i] | b.state[88 * player + 33 + 8 * i]));
function option(blocks, player, choice, raw) {
  const kind = choice & 3, n = choice >> 2, side = raw.slice(88 * player);
  if (kind === SWITCH) return nickname(blocks[player], side[80 + n - 1] - 1);
  return kind === MOVE && n ? words(MOVES[side[24 + 2 * (n - 1)]]).toUpperCase() : null;
}
function describe(blocks, player, choice, raw) {
  const name = option(blocks, player, choice, raw);
  return name ? ((choice & 3) === SWITCH ? 'sends out ' : 'chooses ') + name : (choice & 3) === MOVE ? 'has no choice this turn' : null;
}
function story(engine, [rng, theirs, ours, swaps]) {
  const blocks = [theirs, ours], duel = new Duel(engine, rng, partyOf(theirs), partyOf(ours));
  const look = did => ({did, out: [0, 1].map(p => fighter(blocks, duel.battle, p)), left: [0, 1].map(p => left(blocks, duel.battle, p))});
  const turns = [look([null, null])];
  let before = duel.battle.state;
  for (const swap of swaps) {
    duel.swapped(swap >> 4, swap & 15);
    if (duel.log.length === turns.length) {
      turns.push(look([0, 1].map(p => describe(blocks, p, duel.log[duel.log.length - 1][p], before))));
      before = duel.battle.state;
    }
  }
  return [duel, turns];
}
const result = duel => duel.ran ? (duel.ran === 1 ? 'you ran' : 'the AI ran') : {[WIN]: 'you win', [LOSE]: 'you lose', [TIE]: 'both teams fainted'}[duel.result] || 'unfinished';

const BATTLES = 4000, MISTAKE = 5;           // for each option, and points
const rest = () => new Promise(done => globalThis.setTimeout ? setTimeout(done, 0) : done());      // let the page do something else
async function lookBack(engine, [rng, theirs, ours, swaps]) {
  const duel = new Duel(engine, rng, partyOf(theirs), partyOf(ours)), choices = [];
  let lost = 0, ran = null, first = null;
  for (const swap of swaps) {
    if (duel.over || duel.swaps === 2) { duel.swapped(swap >> 4, swap & 15); continue; }
    const options = engine.choices(duel.battle, 0, duel.kinds[0]), kinds = duel.kinds[0] | duel.kinds[1] << 2, before = duel.battle.state, number = duel.log.length + 1;
    engine.start(duel.battle, kinds, options);
    const habits = engine.habits(BATTLES), chances = new Map();
    for (const c of options) {
      engine.start(duel.battle, kinds, [c]);
      chances.set(c, engine.chance(BATTLES, habits));
    }
    await rest();
    duel.swapped(swap >> 4, swap & 15);
    const chosen = duel.ran ? null : duel.log[duel.log.length - 1][0], best = options.reduce((a, b) => chances.get(b) > chances.get(a) ? b : a), top = chances.get(best);
    const cost = chosen === null ? 0 : top - chances.get(chosen), mistake = cost >= MISTAKE;
    const name = c => ((c & 3) === SWITCH ? 'send out ' : '') + (option([theirs, ours], 0, c, before) || 'nothing');
    if (first === null) first = top;
    ran = top;
    if (options.length > 1) {
      choices.push({number, before: top, chosen: chosen === null ? 'you ran' : name(chosen), best: name(best), left: top - cost, mistake});
      if (mistake) lost += cost;
    }
  }
  return {choices, ran: duel.ran === 1 ? ran : null, luck: choices.length && !duel.ran && (duel.result === WIN || duel.result === LOSE) ? (duel.result === WIN ? 100 : 0) - first + lost : null};
}

// ---- kanto_lab_UI.py ----

const BUSY = ['a battle is going on', 'a battle with another team is going on', 'a trade is being set up right now, try again in a moment'];
const ADVICE = {'unknown command': 'The program on the Pico is older than this page. Copy all of it to the Pico again.',
                'no teams are stored': 'No teams are stored on the Pico yet. Kanto Lab on a computer can put them there.'};
const SWAPPED = 'parties swapped, choose a Pokemon on the Game Boy', DECLINED = 'trade declined on the Game Boy', AGREED = ['Pokemon chosen, confirm the trade', 'trading'];
const clock = () => new Date().toTimeString().slice(0, 5);

class Lost extends Error {}                  // the Pico does not answer at all

class Lab {
  // send(lines): what the Pico answers to these commands. store: see memory(), for the battles and your own team
  constructor(send, store, engine) {
    Object.assign(this, {send, store, engine, args: null, block: null, battle: null, party: null, count: 0, traded: [], looks: 0, waiters: []});
    this.state = {version: 0, connected: false, problem: null, opponent: null, gauntlet: null, waiting: null, working: false, going: false, messages: [], battle: null, review: null,
                  watching: true, offer: null, offering: null, not_taken: null, trade: null};
  }
  set(parts) {
    if (Object.entries(parts).every(([k, v]) => JSON.stringify(this.state[k]) === JSON.stringify(v))) return;
    this.state = {...this.state, ...parts, version: this.state.version + 1};
    for (const done of this.waiters.splice(0)) done(this.state);
  }
  say(message) { this.set({messages: [...this.state.messages, [clock(), message]].slice(-30)}); }
  async ask(line) {
    const [answer] = await this.send([line]);
    return answer.startsWith('OK') ? answer.slice(3) : refuse(answer.slice(4));
  }

  // What the page asks for. The addresses are those of kanto_lab_UI.py

  async get(path) {
    const [what, query] = path.split('?'), ask = Object.fromEntries(new URLSearchParams(query));
    if (what === '/state') return +ask.seen !== this.state.version ? this.state : new Promise(done => this.waiters.push(done));
    if (what === '/options') return this.options();
    if (what === '/moves') return movesAt(ask.pokemon, +ask.level, OURS);
    if (what === '/trade-moves') return movesAt(ask.pokemon, +ask.level, ALL_MOVES);
    if (what === '/battles') return this.saved().map(b => this.headline(b)).reverse();
    const found = this.saved().find(b => b.id === ask.id) || refuse('this battle is not saved'), parts = this.parts(found);
    return {...this.headline(found), turns: story(this.engine, parts)[1], review: await lookBack(this.engine, parts), over: true, notes: impossible(parts[1])};
  }
  async post(path, data) {
    if (path === '/own') this.saveOwn(data);
    else if (path === '/trade') { this.block = buildOffer(data); this.set({offering: readOffer(this.block), not_taken: null}); }
    else {
      const {opponent = null, level} = data, team = opponent === null ? this.own().team : (DATA.trainers[opponent] || [])[1];
      if (level && team && level < lowestLevel(team)) refuse('the lowest level for this team is ' + lowestLevel(team));
      this.args = {...data, opponent};
      this.set({waiting: opponent === null ? this.own().name : opponent.toUpperCase()});
    }
  }
  options() {
    const [size, level] = this.player();
    return {trainers: Object.entries(DATA.trainers).map(([id, [skill, team]]) => ({id, skill, team: team.map(mon => mon.slice(0, 2)), lowest: lowestLevel(team)})),
      skills: Object.keys(DATA.skills), stats: DATA.stats, gauntlet: DATA.gauntlet, four: DATA.four, own: this.own(), last: {size, level},
      pokemon: Object.keys(LEGAL).sort(byName).filter(name => movesAt(name, 100, OURS)[0].length).map(name => [name, lowest(name)]),
      trade: {pokemon: Object.keys(LEGAL).sort(byName), moves: ALL_MOVES, training: Object.keys(DATA.training), first: {...DATA.first, number: 1 + dice(65535)}}};
  }

  // Kept in this browser

  read(key, other) { try { return JSON.parse(this.store.getItem(key)) || other; } catch (e) { return other; } }
  own() { return this.read('team', DATA.own); }
  saveOwn({name, team}) {
    checkName(name, 'the trainer\'s');
    for (const [who, , moves] of team) if (!moves.length || new Set(moves).size < moves.length) refuse(who + ' needs 1 to 4 different moves');
    checkTeam(buildTeam(team, name));
    this.store.setItem('team', JSON.stringify({name, team}));
  }
  saved() { return this.read('battles', []); }
  parts(saved) { return [saved.random, saved.player, saved.ai, saved.swaps].map(unhex); }
  headline(saved) {
    const [, theirs, ours] = this.parts(saved);
    return {id: saved.id, you: trainerOf(theirs), opponent: trainerOf(ours), result: saved.result, team: partyOf(theirs).map((_, i) => nickname(theirs, i))};
  }
  save({id, parts}, duel) {
    const [random, player, ai, swaps] = parts.map(hex), others = this.saved().filter(b => b.random !== random);
    try { this.store.setItem('battles', JSON.stringify([...others, {id, result: result(duel), random, player, ai, swaps}].sort((a, b) => byName(a.id, b.id)).slice(-500))); }
    catch (e) { this.say('This browser has no room for more battles.'); }
  }
  player() {                                 // [how many Pokemon you brought last time, their highest level]
    const last = this.saved().pop();
    if (!last) return [6, 50];
    const mons = partyOf(unhex(last.player));
    return [mons.length, Math.max(...mons.map(mon => mon[33]))];
  }

  // Following the Pico. look() is called again and again

  async look() {
    try { await this.lookOnce(); }
    catch (e) {
      if (!(e instanceof Lost)) throw e;
      this.looks = 0;
      this.set({connected: false, going: false, problem: 'this device cannot reach the Pico'});
    }
  }
  async lookOnce() {
    const full = this.looks++ % 4 === 0;     // the rest changes less often
    const answers = await this.send(['GAME', 'STATUS', ...(full ? ['OURS', 'GAUNTLET', 'OFFER'] : [])]);
    const [game, status, ours, gauntlet, offer] = answers.map(a => a.startsWith('OK') ? a.slice(3) : null);
    this.set({connected: true, problem: null});
    if (full) this.lookAtPico(ours, gauntlet, offer);
    await this.follow(game);
    if (!this.state.going) {
      await this.lookAtTrade(status);
      if (this.block && !AGREED.includes(this.state.trade.message)) await this.bringOffer();
      if (this.args) await this.bring();
    }
  }
  lookAtPico(ours, gauntlet, offer) {
    let opponent = null, place = null;
    if (ours) {
      const block = unhex(ours), name = trainerOf(block), mons = partyOf(block);
      opponent = {name, size: mons.length, team: name === 'RANDOM' ? null : mons.map(mon => [BY_NUMBER[mon[0]] || '?', mon[33]])};
    }
    if (gauntlet) { const [on, at, count, lost, done] = gauntlet.split(' ').map(Number); place = {on: !!on, at, count, lost, done}; }
    this.set({opponent, gauntlet: place, ...(offer !== null ? {offer: offer ? readOffer(unhex(offer)) : null} : {})});
  }
  async follow(game) {
    const [number, going, log] = game.split(' '), on = going === '1';
    try { await this.catchUp(number, unhex(log || '')); }
    catch (e) {
      if (e instanceof Lost) throw e;
      this.battle = {number, failed: true};  // nothing to show for this battle. The Pico plays on
      this.say(`Cannot follow this battle: ${e.message}.`);
    }
    this.set({going: on});
    if (!on) this.cutOff();
  }
  async catchUp(number, swaps) {
    let b = this.battle, news = false;
    if (b && b.number === number && b.failed) return;
    if (number !== '0' && (!b || b.number !== number || swaps.length < b.parts[3].length)) {
      const [which, raw, block] = (await this.ask('BATTLE')).split(' ');
      if (which !== number) return;          // it has only just begun
      const [random, theirs] = split(unhex(raw)), known = this.saved().find(old => old.random === hex(random));
      const now = new Date(), id = new Date(now - now.getTimezoneOffset() * 60000).toISOString().slice(0, 19).replace('T', '_').replaceAll(':', '.');
      b = this.battle = {number, id: known ? known.id : id, parts: [random, theirs, unhex(block), new Uint8Array()], over: false};
      this.set({review: null});
      news = true;
    }
    if (b && b.number === number && (news || swaps.length > b.parts[3].length)) {
      b.parts[3] = swaps;
      const [duel, turns] = story(this.engine, b.parts);
      this.save(b, duel);
      this.set({battle: {id: b.id, you: trainerOf(b.parts[1]), opponent: trainerOf(b.parts[2]), turns, over: duel.over, result: duel.over ? result(duel) : null, notes: impossible(b.parts[1])}});
      if (duel.over && !b.over) { b.over = true; this.looks = 0; this.reviewing = this.review(b); }
    }
  }
  cutOff() {
    const battle = this.state.battle;
    if (battle && !battle.over) this.set({battle: {...battle, over: true, result: 'cut off'}});
  }
  async review(b) {
    const look = await lookBack(this.engine, b.parts);
    if (this.state.battle.id === b.id) this.set({review: look});
  }
  async lookAtTrade(status) {
    const [, loaded, count, message] = status.match(/^(\d) (\d+) (.*)$/), before = this.state.trade, now = {loaded: loaded === '1', count: +count, message};
    let shown = null;
    if (message !== SWAPPED) shown = before && [...AGREED, DECLINED].includes(message) ? before.shown : null;
    else if (before && before.message === message && before.count === now.count && before.loaded === now.loaded) shown = before.shown;
    else {                                   // the Game Boy has just sent its party, before the first trade or after one
      shown = this.state.offer;
      try {
        const party = new Party(unhex(await this.ask('PARTIES'))), done = this.party && this.party.trade(party);
        if (done && this.count === now.count - 1) this.traded = [...this.traded, [clock(), ...done]].slice(-30);
        Object.assign(this, {party, count: now.count});
      } catch (e) {
        if (e instanceof Lost) throw e;
        this.party = null;
      }
    }
    this.set({trade: {...now, shown, party: shown && this.party ? this.party.names() : null, done: this.traded}});
  }
  async bringOffer() {
    const block = this.block;
    let not_taken = null;
    try { await this.ask('LOAD ' + hex(block)); }
    catch (e) { if (BUSY.includes(e.message) || e instanceof Lost) return; not_taken = e.message; }
    if (!not_taken) this.set({offer: readOffer(block)});
    if (this.block === block) { this.block = null; this.set({offering: null, not_taken}); }
  }
  async bring() {                            // the next opponent
    const args = this.args;
    this.set({working: true});
    try {
      await this.change(args);
      if (this.args === args) { this.args = null; this.set({waiting: null}); }
    } catch (e) {
      if (!BUSY.includes(e.message) && !(e instanceof Lost)) {
        const why = ADVICE[e.message] || e.message;
        this.say(why[0].toUpperCase() + why.slice(1));
        if (this.args === args) { this.args = null; this.set({waiting: null}); }
      }
    }
    this.looks = 0;
    this.set({working: false});
  }
  async change({opponent, level = null, size = null, skill = null, stats = null, restart = false}) {
    if (opponent === 'gauntlet') {
      const file = gauntletFile(level, skill, stats || 'trainer');
      let has = null;
      try { has = (await this.ask('GAUNTLET')).split(' ').pop(); } catch (e) { if (e.message !== 'no gauntlet is stored') throw e; }
      if (has === null || (level || skill || stats) && has !== crc32(file.slice(8)).toString(16).padStart(8, '0')) {
        for (let at = 0; at < file.length; at += 1024) await this.ask(`STORE ${at} ${hex(file.slice(at, at + 1024))}`);
        await this.ask('STORED');
      }
      await this.ask('GAUNTLET ' + (restart ? 'NEW' : 'GO'));
    } else if (opponent === 'stored') {
      const [, think] = (await this.ask(['STOCK', size || 0, level || 0, ...this.player()].join(' '))).split(' ');
      await this.ask('THINK ' + (skill ? DATA.skills[skill] : think));
    } else {
      const [usual, team, name] = opponent === null ? ['expert', this.own().team, this.own().name] : [...DATA.trainers[opponent], opponent.toUpperCase()];
      await this.ask('TEAM ' + hex(checkTeam(buildTeam(level ? scaled(team, level) : team, name, stats || 'trainer'))));
      await this.ask('THINK ' + DATA.skills[skill || usual]);
    }
  }
}

async function overWifi(lines) {
  const waits = new AbortController(), timer = setTimeout(() => waits.abort(), 6000);
  try {
    const answer = await fetch('/ask', {method: 'POST', headers: {'Content-Type': 'application/json'}, body: JSON.stringify(lines), signal: waits.signal});
    if (!answer.ok) throw 0;
    return await answer.json();
  } catch (e) { throw new Lost('the Pico does not answer'); }
  finally { clearTimeout(timer); }
}
function memory() {                          // the window that opens by itself may have none
  try { localStorage.getItem('team'); return localStorage; }
  catch (e) { const kept = {}; return {getItem: key => key in kept ? kept[key] : null, setItem: (key, value) => { kept[key] = value; }}; }
}
const newEngine = async wasm => new Engine((await WebAssembly.instantiate(Uint8Array.from(atob(wasm), c => c.charCodeAt(0)))).instance.exports);

function start() {                           // for the page. Returns what answers its get() and post()
  const ready = newEngine(WASM).then(engine => {
    const lab = new Lab(overWifi, memory(), engine);
    (async () => {
      for (;;) {
        if (!document.hidden) try { await lab.look(); } catch (e) { lab.say('Something went wrong: ' + e.message); }
        await new Promise(done => setTimeout(done, 700));
      }
    })();
    return lab;
  });
  return {get: async path => (await ready).get(path), post: async (path, data) => (await ready).post(path, data)};
}
return {start, newEngine, Lab, Lost, hex, unhex, reach, lowest, problem, fit, movesAt, OURS, ALL_MOVES, buildTeam, scaled, lowestLevel, gauntletFile, buildOffer, readOffer, split, story, result, lookBack, impossible};
})();
