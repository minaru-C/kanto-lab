"""Trainers from Pokemon Red to battle against, from the easiest to the hardest.

Each one has the team from the game. A trainer is harder because of the Pokemon, and because the AI thinks more.
Moves our side cannot have (see README.md) are replaced: Hitmonchan's Counter and Pidgeot's Mirror Move. So are three
moves with which the game itself cheats: Razor Leaf and Petal Dance of Erika's team, which they learn at level 33, and
the Barrier of Lance's Dragonite, which it never learns.
"""
import random

import legal
import trade_builder as tb

# How many times the AI plays the battle to the end before it chooses. Against expert, with both sides using the
# same teams, easy won 10%, normal 25% and hard 41% of 600 test battles each.
SKILLS = {'easy': 10, 'normal': 40, 'hard': 300, 'expert': 3000}

# How good a random team is, see random_teams.py and strong_teams.py
TEAMS = {
    'mixed': 'any Pokemon, and the strong ones have lower levels',
    'even': 'any Pokemon but Mewtwo and Mew, all at the same level',
    'strong': 'what good players use and put together, all at the same level',
    'best': 'the best of 24 strong teams, after the AI has tried them all',
}

# One setting for both: (team, skill). A player as good as expert, with random fully evolved Pokemon of the same level,
# won about 99, 80, 50, 25 and 15% of 180 or more test battles against each.
DIFFICULTIES = {
    'easy': ('mixed', 'easy'),
    'normal': ('strong', 'normal'),
    'hard': ('strong', 'hard'),
    'expert': ('strong', 'expert'),
    'champion': ('best', 'expert'),
}

# How good the Pokemon themselves are: their DVs (0 to 15, fixed when a Pokemon is caught) and stat experience (from
# vitamins and battles).
STATS = {
    'trainer': 'like the trainers in the game: average DVs, no stat experience',
    'wild': 'as if just caught: random DVs, no stat experience',
    'trained': 'random DVs, and ten of every vitamin',
    'max': 'perfect DVs, and the most stat experience a Pokemon of that level can have',
}
VITAMINS = 25600                                # stat experience from ten, after which they stop working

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
        ('Victreebel', 29, ['Mega_Drain', 'Wrap', 'Poison_Powder', 'Sleep_Powder']),
        ('Tangela', 24, ['Constrict', 'Bind']),
        ('Vileplume', 29, ['Acid', 'Poison_Powder', 'Mega_Drain', 'Sleep_Powder'])]),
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
        ('Dragonite', 62, ['Agility', 'Slam', 'Dragon_Rage', 'Hyper_Beam'])]),
    'champion': ('expert', [
        ('Pidgeot', 61, ['Whirlwind', 'Wing_Attack', 'Sky_Attack', 'Agility']),
        ('Alakazam', 59, ['Psybeam', 'Recover', 'Psychic', 'Reflect']),
        ('Rhydon', 61, ['Tail_Whip', 'Fury_Attack', 'Horn_Drill', 'Leer']),
        ('Arcanine', 61, ['Roar', 'Ember', 'Leer', 'Take_Down']),
        ('Exeggutor', 63, ['Barrage', 'Hypnosis', 'Stomp']),
        ('Blastoise', 65, ['Bite', 'Withdraw', 'Blizzard', 'Hydro_Pump'])]),
}

# The order of the gauntlet. Whoever loses to one of the last five starts again at the first of them, as in the game.
GAUNTLET = ['brock', 'misty', 'lt.surge', 'erika', 'koga', 'sabrina', 'blaine', 'giovanni',
            'lorelei', 'bruno', 'agatha', 'lance', 'champion']
ELITE_FOUR = GAUNTLET.index('lorelei')


def scaled(team, level):
    """The same team with its strongest Pokemon at this level and the others in proportion.

    All of it stays possible: a Pokemon that cannot have such a low level is what it evolved from, and moves it cannot
    know yet become the last ones it learned. A Pokemon that does not exist at this level or below is left out.
    """
    team = [mon for mon in team if min(map(legal.lowest, legal.family(mon[0]))) <= level]
    if not team:
        raise ValueError('none of these Pokemon can have such a low level')
    top, result = max(own for _, own, _ in team), []
    for name, own, moves in team:
        now = max(2, round(own * level / top))
        young = [stage for stage in legal.family(name) if legal.lowest(stage) <= now]
        if young:
            name = young[-1]
        else:                                       # the weakest it can be, if the level allows that
            name = min(legal.family(name), key=legal.lowest)
            now = legal.lowest(name)
        result.append((name, now, legal.fit(name, now, moves)))
    return result


def lowest_level(team):
    """The lowest level this team can be scaled to."""
    return min(legal.lowest(stage) for name, _, _ in team for stage in legal.family(name))


def most_stat_exp(name, level, growth):
    """The most stat experience it can have in every stat: vitamins, and battles since it was caught.

    Weak wild Pokemon, such as a level 2 Pidgey, give more than 2 points in every stat for each point of experience.
    This counts 1. At level 100 the experience stops but the training does not.
    """
    battles = tb.get_EXP(growth, level + 1) - 1 - tb.get_EXP(growth, legal.lowest(name)) if level < 100 else 65535
    return min(65535, VITAMINS + battles)


def quality(stats, name, level, growth, r=random):
    """([stat experience for HP, attack, defense, speed, special], [DVs for attack, defense, speed, special])"""
    if stats == 'max':
        return [most_stat_exp(name, level, growth)] * 5, [15] * 4
    if stats == 'trainer':
        return [0] * 5, [9, 8, 8, 8]
    return [VITAMINS if stats == 'trained' else 0] * 5, [r.randint(0, 15) for _ in range(4)]
