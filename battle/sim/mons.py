"""Build blocks exactly the way mon_trade_UI.py does, using trade_builder.py and the JSON files."""
import json, sys
sys.dont_write_bytecode = True
from gbsim import PROJ
sys.path[:0] = [str(PROJ), str(PROJ / 'pico')]
import trade_builder as tb
J = lambda n: json.load(open(PROJ / n, encoding='utf-8'))
species_to_id = J('species.json'); type_to_index = J('type.json'); base_stat = J('species_to_cr_type_growth_base_stats.json')
moves = J('moves_with_pp.json'); c2b = {c: int(b) for b, c in J('char_byte.json').items()}
typed = {s: [cr, type_to_index[a], type_to_index[b], g, st] for s, [cr, a, b, g, st] in base_stat.items()}
def build(species='Mew', level=50, ot='RED', ot_id=12345, mv=('Surf', 'Fly', 'Cut', 'Strength'), ev=0, dv=(15, 10, 10, 10), trainer=None):
    ot_name = tb.get_TRAINER_name(ot, c2b)
    mon = tb.generate_mon_block(base_stat, species_to_id, typed, moves, species, *mv, ot_id, *([ev] * 5), *dv, level)
    block = tb.generate_trade_block(species, species_to_id, mon, ot_name, tb.get_mon_nickname(species, c2b))
    return bytes(tb.get_TRAINER_name(trainer, c2b) if trainer else ot_name) + bytes(block)
