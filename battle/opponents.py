"""Trainers from Pokemon Red to battle against, from the easiest to the hardest.

Each one has the team from the game. A trainer is harder because of the Pokemon, and because the AI thinks more.
Moves our side cannot have (see README.md) are replaced: Hitmonchan's Counter and Pidgeot's Mirror Move.
"""
# How many times the AI plays the battle to the end before it chooses. Against expert, with both sides using the
# same teams, easy won 10%, normal 25% and hard 41% of 600 test battles each.
SKILLS = {'easy': 10, 'normal': 40, 'hard': 300, 'expert': 3000}

TRAINERS = {                                    # name: (skill, team)
    'rival': ('easy', [
        ('Squirtle', 5, ['Tackle', 'Tail_Whip'])]),
    'bugcatcher': ('easy', [
        ('Weedle', 7, ['Poison_Sting', 'String_Shot']),
        ('Kakuna', 7, ['Harden']),
        ('Weedle', 7, ['Poison_Sting', 'String_Shot'])]),
    'youngster': ('easy', [
        ('Rattata', 11, ['Tackle', 'Tail_Whip', 'Quick_Attack']),
        ('Ekans', 11, ['Wrap', 'Leer', 'Poison_Sting'])]),
    'brock': ('normal', [
        ('Geodude', 12, ['Tackle', 'Defense_Curl']),
        ('Onix', 14, ['Tackle', 'Screech', 'Bide'])]),
    'misty': ('normal', [
        ('Staryu', 18, ['Tackle', 'Water_Gun']),
        ('Starmie', 21, ['Tackle', 'Water_Gun', 'Bubble_Beam'])]),
    'lt.surge': ('normal', [
        ('Voltorb', 21, ['Tackle', 'Screech', 'Sonic_Boom']),
        ('Pikachu', 18, ['Thunder_Shock', 'Growl', 'Thunder_Wave', 'Quick_Attack']),
        ('Raichu', 24, ['Thunder_Shock', 'Growl', 'Thunderbolt'])]),
    'erika': ('hard', [
        ('Victreebel', 29, ['Razor_Leaf', 'Wrap', 'Poison_Powder', 'Sleep_Powder']),
        ('Tangela', 24, ['Constrict', 'Bind']),
        ('Vileplume', 29, ['Petal_Dance', 'Poison_Powder', 'Mega_Drain', 'Sleep_Powder'])]),
    'koga': ('hard', [
        ('Koffing', 37, ['Tackle', 'Smog', 'Sludge', 'Smokescreen']),
        ('Muk', 39, ['Disable', 'Poison_Gas', 'Minimize', 'Sludge']),
        ('Koffing', 37, ['Tackle', 'Smog', 'Sludge', 'Smokescreen']),
        ('Weezing', 43, ['Smog', 'Sludge', 'Toxic', 'Self_Destruct'])]),
    'sabrina': ('hard', [
        ('Kadabra', 38, ['Disable', 'Psybeam', 'Recover', 'Psychic']),
        ('Mr. Mime', 37, ['Confusion', 'Barrier', 'Light_Screen', 'Double_Slap']),
        ('Venomoth', 38, ['Poison_Powder', 'Leech_Life', 'Stun_Spore', 'Psybeam']),
        ('Alakazam', 43, ['Psybeam', 'Recover', 'Psywave', 'Reflect'])]),
    'blaine': ('hard', [
        ('Growlithe', 42, ['Ember', 'Leer', 'Take_Down', 'Agility']),
        ('Ponyta', 40, ['Tail_Whip', 'Stomp', 'Growl', 'Fire_Spin']),
        ('Rapidash', 42, ['Tail_Whip', 'Stomp', 'Growl', 'Fire_Spin']),
        ('Arcanine', 47, ['Roar', 'Ember', 'Fire_Blast', 'Take_Down'])]),
    'giovanni': ('expert', [
        ('Rhyhorn', 45, ['Stomp', 'Tail_Whip', 'Fury_Attack', 'Horn_Drill']),
        ('Dugtrio', 42, ['Growl', 'Dig', 'Sand_Attack', 'Slash']),
        ('Nidoqueen', 44, ['Scratch', 'Tail_Whip', 'Body_Slam', 'Poison_Sting']),
        ('Nidoking', 45, ['Tackle', 'Horn_Attack', 'Poison_Sting', 'Thrash']),
        ('Rhydon', 50, ['Stomp', 'Tail_Whip', 'Fissure', 'Horn_Drill'])]),
    'lorelei': ('expert', [
        ('Dewgong', 54, ['Growl', 'Aurora_Beam', 'Rest', 'Take_Down']),
        ('Cloyster', 53, ['Supersonic', 'Clamp', 'Aurora_Beam', 'Spike_Cannon']),
        ('Slowbro', 54, ['Growl', 'Water_Gun', 'Withdraw', 'Amnesia']),
        ('Jynx', 56, ['Double_Slap', 'Ice_Punch', 'Body_Slam', 'Thrash']),
        ('Lapras', 56, ['Body_Slam', 'Confuse_Ray', 'Blizzard', 'Hydro_Pump'])]),
    'bruno': ('expert', [
        ('Onix', 53, ['Rock_Throw', 'Rage', 'Slam', 'Harden']),
        ('Hitmonchan', 55, ['Ice_Punch', 'Thunder_Punch', 'Mega_Punch', 'Fire_Punch']),
        ('Hitmonlee', 55, ['Jump_Kick', 'Focus_Energy', 'Hi_Jump_Kick', 'Mega_Kick']),
        ('Onix', 56, ['Rock_Throw', 'Rage', 'Slam', 'Harden']),
        ('Machamp', 58, ['Leer', 'Focus_Energy', 'Fissure', 'Submission'])]),
    'agatha': ('expert', [
        ('Gengar', 56, ['Confuse_Ray', 'Night_Shade', 'Hypnosis', 'Dream_Eater']),
        ('Golbat', 56, ['Supersonic', 'Confuse_Ray', 'Wing_Attack', 'Haze']),
        ('Haunter', 55, ['Confuse_Ray', 'Night_Shade', 'Hypnosis', 'Dream_Eater']),
        ('Arbok', 58, ['Bite', 'Glare', 'Screech', 'Acid']),
        ('Gengar', 60, ['Confuse_Ray', 'Night_Shade', 'Toxic', 'Dream_Eater'])]),
    'lance': ('expert', [
        ('Gyarados', 58, ['Dragon_Rage', 'Leer', 'Hydro_Pump', 'Hyper_Beam']),
        ('Dragonair', 56, ['Agility', 'Slam', 'Dragon_Rage', 'Hyper_Beam']),
        ('Dragonair', 56, ['Agility', 'Slam', 'Dragon_Rage', 'Hyper_Beam']),
        ('Aerodactyl', 60, ['Supersonic', 'Bite', 'Take_Down', 'Hyper_Beam']),
        ('Dragonite', 62, ['Agility', 'Slam', 'Barrier', 'Hyper_Beam'])]),
    'champion': ('expert', [
        ('Pidgeot', 61, ['Whirlwind', 'Wing_Attack', 'Sky_Attack', 'Agility']),
        ('Alakazam', 59, ['Psybeam', 'Recover', 'Psychic', 'Reflect']),
        ('Rhydon', 61, ['Tail_Whip', 'Fury_Attack', 'Horn_Drill', 'Leer']),
        ('Arcanine', 61, ['Roar', 'Ember', 'Leer', 'Take_Down']),
        ('Exeggutor', 63, ['Barrage', 'Hypnosis', 'Stomp']),
        ('Blastoise', 65, ['Bite', 'Withdraw', 'Blizzard', 'Hydro_Pump'])]),
}


def scaled(team, level):
    """The same team with its strongest Pokemon at this level and the others in proportion."""
    top = max(mon[1] for mon in team)
    return [(name, max(2, round(own * level / top)), moves) for name, own, moves in team]
