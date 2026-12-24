"""Make legal_data.json from PokeAPI's tables (BSD license, see licenses/pokeapi.txt).

    python3 battle/make_legal_data.py               # downloads about 25 MB
    python3 battle/make_legal_data.py file:///...   # or uses a folder that has the tables

PokeAPI keeps Red/Blue and Yellow apart, which matters: a Pokemon starts with the moves of the game it was caught in.
"""
import collections, csv, io, json, pathlib, sys, urllib.request

HERE = pathlib.Path(__file__).parent
sys.path[:0] = [str(HERE.parent / 'pico')]
import legal
from gen1_duel import POKEDEX

SOURCE = 'https://raw.githubusercontent.com/PokeAPI/pokeapi/acf7a9d3a061c6865648e8dc6ce970ae664962fc/data/v2/csv/'
RED_BLUE, YELLOW = 1, 2
LEVEL_UP, MACHINE, STADIUM_SURF = 1, 4, 5
# Trades with people in the games: you get a Pokemon of the same level as yours. (PokeAPI only has example levels.)
TRADES = [('Nidorino', 'Nidorina', RED_BLUE), ('Abra', 'Mr. Mime', RED_BLUE), ('Ponyta', 'Seel', RED_BLUE),
          ('Spearow', 'Farfetch’d', RED_BLUE), ('Slowbro', 'Lickitung', RED_BLUE), ('Poliwhirl', 'Jynx', RED_BLUE),
          ('Raichu', 'Electrode', RED_BLUE), ('Venonat', 'Tangela', RED_BLUE), ('Nidoran♂', 'Nidoran♀', RED_BLUE),
          ('Lickitung', 'Dugtrio', YELLOW), ('Clefairy', 'Mr. Mime', YELLOW), ('Kangaskhan', 'Muk', YELLOW),
          ('Cubone', 'Machoke', YELLOW), ('Golduck', 'Rhydon', YELLOW), ('Growlithe', 'Dewgong', YELLOW),
          ('Tangela', 'Parasect', YELLOW)]
# Mew from Nintendo's events and prizes from Pokemon Stadium, outside Japan. From Pokemon Showdown's Gen 1 data (MIT license).
GIFTS = [('Mew', 5, ['Pound']), ('Pikachu', 5, ['Thunder_Shock', 'Growl', 'Surf']), ('Psyduck', 15, ['Scratch', 'Amnesia']),
         ('Hitmonlee', 20, ['Double_Kick', 'Meditate']), ('Hitmonchan', 20, ['Comet_Punch', 'Agility']),
         ('Omanyte', 20, ['Water_Gun', 'Withdraw']), ('Kabuto', 20, ['Scratch', 'Harden'])]


def rows(name):
    with urllib.request.urlopen((sys.argv[1].rstrip('/') + '/' if len(sys.argv) > 1 else SOURCE) + name + '.csv') as f:
        for row in csv.DictReader(io.TextIOWrapper(f, encoding='utf-8')):
            yield {k: int(v) if v.isdecimal() else v for k, v in row.items()}


def main():
    table = lambda name: json.loads((HERE.parent / name).read_text(encoding='utf-8'))
    name = {POKEDEX[i - 1]: who for who, i in table('species.json').items()}
    move = {m['id']: what for what, m in table('moves_with_pp.json').items()}
    data = legal.DATA = {name[d]: {'from': None, 'at': 0, 'starts': [], 'levels': [], 'machines': []} for d in range(1, 152)}
    learned = {RED_BLUE: collections.defaultdict(list), YELLOW: collections.defaultdict(list)}

    for r in rows('pokemon_moves'):
        if r['version_group_id'] in learned and r['pokemon_id'] <= 151:
            who, what = name[r['pokemon_id']], move[r['move_id']]
            if r['pokemon_move_method_id'] == LEVEL_UP:
                learned[r['version_group_id']][who].append((r['level'], r['order'] or 0, what))
            elif r['pokemon_move_method_id'] in (MACHINE, STADIUM_SURF):
                data[who]['machines'].append(what)
    for game in learned.values():
        for who, moves in game.items():
            first = {level: what for level, _, what in sorted(moves, reverse=True) if level > 1}
            data[who]['levels'] += [list(x) for x in first.items()]     # the game teaches only the first move of a level
    for d in data.values():
        d['machines'] = sorted(set(d['machines']))
        d['levels'] = [list(x) for x in sorted({tuple(x) for x in d['levels']})]

    for r in rows('pokemon_species'):
        if r['id'] <= 151 and r['evolves_from_species_id'] and r['evolves_from_species_id'] <= 151:
            data[name[r['id']]]['from'] = name[r['evolves_from_species_id']]
    for r in rows('pokemon_evolution'):
        if r['evolved_species_id'] <= 151 and r['version_group_id'] == RED_BLUE and data[name[r['evolved_species_id']]]['from']:
            data[name[r['evolved_species_id']]]['at'] = r['minimum_level'] or 0

    def start(who, level, game):
        """The moves a Pokemon has when the game makes it: the first four slots, then newer moves push out the oldest."""
        known = []
        for at, _, what in sorted(learned[game][who]):
            if at <= level and what not in known:
                known = (known + [what])[-4:]
        return [level, known]
    lowest = {}
    trade = {r['id'] for r in rows('encounter_methods') if r['identifier'] == 'npc-trade'}
    trade = {r['id'] for r in rows('encounter_slots') if r['encounter_method_id'] in trade}
    for r in rows('encounters'):
        if r['version_id'] <= 3 and r['encounter_slot_id'] not in trade:
            key = name[r['pokemon_id']], YELLOW if r['version_id'] == 3 else RED_BLUE
            lowest[key] = min(lowest.get(key, 100), r['min_level'])
    for (who, game), level in lowest.items():
        data[who]['starts'].append(start(who, level, game))
    for who, level, moves in GIFTS:
        data[who]['starts'].append([level, moves])
    for _ in range(3):                              # some trades need a Pokemon from another trade
        for ours, theirs, game in TRADES:
            legal.reach.cache_clear(); legal.lowest.cache_clear()
            try:
                new = start(theirs, legal.lowest(ours), game)
            except StopIteration:
                continue
            if new not in data[theirs]['starts']:
                data[theirs]['starts'].append(new)
    for d in data.values():
        d['starts'] = [s for i, s in enumerate(sorted(d['starts'])) if s not in sorted(d['starts'])[:i]]
    (HERE / 'legal_data.json').write_text('{\n' + ',\n'.join('%s: %s' % (json.dumps(k, ensure_ascii=False), json.dumps(v))
                                                              for k, v in data.items()) + '\n}\n', encoding='utf-8')


if __name__ == '__main__':
    main()
