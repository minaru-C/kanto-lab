"""Give the Pico a team, then watch, save and look back at the battles it plays against your Game Boy.

    python3 battle/play.py                    your own team, made on the web page (kanto_lab_UI.py) or TEAM in lab.py
    python3 battle/play.py brock              a trainer from the game (python3 battle/play.py list shows them all)
    python3 battle/play.py brock --level 10   the same, with the strongest Pokemon at level 10
    python3 battle/play.py brock --skill hard easy, normal, hard or expert
    python3 battle/play.py brock --stats max  better Pokemon: trainer, wild, trained or max
    python3 battle/play.py random             a new random team for every battle (--size 3: with 3 Pokemon)
    python3 battle/play.py random --difficulty hard     easy, normal, hard, expert or champion: better teams and a
                                              smarter AI. Or choose them yourself with --team and --skill
    python3 battle/play.py gauntlet           every gym leader, the Elite Four and the champion, one after the other. The
                                              Pico remembers how far you are (--restart: from Brock again)
    python3 battle/play.py review             look back at the last battle, or at the file you name

    python3 battle/play.py random --difficulty hard --store     1,000 teams on the Pico, so it brings a new one to every
                                              battle without this computer. Add --latest for this month's statistics
    python3 battle/play.py stored             back to those teams after you played somebody else

The Pico remembers its team and plays by itself, so this program is only needed to change the opponent and to
watch. Stop it with Ctrl-C at any time, even during a battle. The web page does the same in a browser.
"""
import argparse, pathlib, sys, time

import lab                                      # this one also finds the other folders
import pico_link
import team_store
from battle_link import Engine, Match
from opponents import DIFFICULTIES, SKILLS, STATS, TEAMS, TRAINERS
from review import MISTAKE


def show(turn, opponent):
    """Both Pokemon, to check against the Game Boy: your HP is a number there, the AI's only a bar."""
    for who, (name, level, hp, full, status) in zip(('You', opponent), turn.out):
        bar = hp * 48 // full if hp * 48 >= full else min(hp, 1)        # the game's own bar is 48 dots long
        print('  %-10s %-10s L%-3d %3d/%-3d [%s] %s' % (who, name, level, hp, full, ('#' * -(-bar // 2)).ljust(24, '.'), status))


def show_review(engine, battle):
    """Print how likely you were to win before each choice, and where another one was better."""
    look, opponent = lab.look_back(engine, *battle), lab.trainer_name(battle[2])
    if not look.choices:
        return
    print('\nYour chance to win before each choice, as the AI sees it:')
    for c in look.choices:
        print('  %3d  %3.0f%% [%s] %s' % (c.number, c.before, ('#' * round(c.before / 5)).ljust(20, '.'), c.chosen)
              + (', but %s was better: this left you %.0f%%' % (c.best, c.left) if c.mistake else ''))
    mistakes = [c for c in look.choices if c.mistake]
    if look.ran is not None:
        print('You ran when you had a %.0f%% chance to win.' % look.ran)
    if mistakes:
        worst = max(mistakes, key=lambda c: c.before - c.left)
        print('Choices that cost you %d points or more: %d of %d. The most expensive was number %d (%.0f points).'
              % (MISTAKE, len(mistakes), len(look.choices), worst.number, worst.before - worst.left))
    elif look.ran is None:
        print('No choice cost you %d points or more. Well played!' % MISTAKE)
    if look.luck is not None:
        print('Luck and %s\'s choices were worth %.0f points %s you.' % (opponent, abs(look.luck), 'for' if look.luck >= 0 else 'against'))


def play(match, wait=lambda: time.sleep(0.05), ended=lambda: None):
    """Show battles until stopped. Calls ended() after each one."""
    for what, path in lab.follow(match, wait):
        turns, opponent = lab.told(match), lab.trainer_name(match.block)
        if what == 'start':
            print('\n=== Battle against %s ===' % lab.trainer_name(match.theirs))
            for wrong in lab.impossible(match.theirs):
                print('  Your team is not possible with Gen 1 games alone: %s.' % wrong)
            if len(turns) > 1:
                print('  (carrying on after %d turns)' % (len(turns) - 1))
            seen = len(turns)
            show(turns[-1], opponent)
        for turn in turns[seen:]:
            for who, did in zip(('You', opponent), turn.did):
                if did: print('  %s: %s' % (who, did))
            print('--- after choice %d' % turn.number); show(turn, opponent)
        seen = len(turns)
        if what == 'over':
            print('=== %s ===' % lab.result(match.duel).capitalize())
            ended()
            show_review(match.engine, (match.rng, match.theirs, match.block, match.raw_log))
            print('Saved as %s.\nSit down again for another battle.' % path)


def review_file(path):
    """Look back at a saved battle. path: None for the last one."""
    files = lab.saved_battles()
    if not path and not files:
        sys.exit('No battle is saved yet.')
    path = pathlib.Path(path or files[0])
    try:
        result, battle = lab.read_battle(path)
    except ValueError as e:
        sys.exit(str(e))
    print('%s, against %s: %s' % (path.stem, lab.trainer_name(battle[2]), result))
    show_review(Engine(), battle)


def list_trainers():
    for name, (skill, team) in TRAINERS.items():
        print('%-11s %-7s %s' % (name, skill, ', '.join('%s %d' % mon[:2] for mon in team)))
    print('%-11s %-7s a new team for every battle' % ('random', 'expert'))
    print('\nFor random, --difficulty chooses a team and a skill:')
    for name, (kind, skill) in DIFFICULTIES.items():
        print('  %-9s --team %-7s --skill %s' % (name, kind, skill))
    for option, choices in (('team', TEAMS), ('stats', STATS)):
        print('\n--%s says how good the %s:' % (option, 'random team is' if option == 'team' else 'Pokemon themselves are'))
        for name, what in choices.items():
            print('  %-9s %s' % (name, what))


def watch(change):
    """Show the battles. change(ask, first): called with each connection to the Pico and after every battle."""
    while True:
        try:
            with pico_link.Pico() as pico:
                try:
                    if not change(pico.ask, True):
                        print('It changes when this battle is over.')
                except ValueError as e:
                    if str(e) == 'unknown command':
                        sys.exit('The Pico has an older version of the program. Copy the new one to it, see README.md.')
                    if str(e) == 'no teams are stored':
                        sys.exit('No teams are stored on the Pico yet. Store some with: play.py random --store')
                    raise
                print('Talk to the Cable Club attendant, choose COLOSSEUM, and sit down at the table.')
                match = Match(pico.ask)
                while True:
                    try:
                        play(match, ended=lambda: change(pico.ask, False))
                    except ValueError as e:     # nothing to show for this battle. The Pico plays on
                        print('Cannot follow this battle: %s' % e)
        except ConnectionError as e:
            print('Problem: %s. Trying again...' % e)
            time.sleep(3)


def main():
    p = argparse.ArgumentParser(description='Choose who the Pico plays as, and watch its battles.')
    p.add_argument('opponent', nargs='?', type=str.lower, metavar='opponent',
                   choices=[*TRAINERS, 'random', 'stored', 'gauntlet', 'list', 'review'],
                   help='a trainer, or: random, stored, gauntlet, list, review. Nothing for your own team')
    p.add_argument('file', nargs='?', help='for review: a saved battle')
    p.add_argument('--level', type=int, metavar='2-100', help='for its strongest Pokemon')
    p.add_argument('--size', type=int, metavar='1-6', help='how many Pokemon a random team has')
    p.add_argument('--difficulty', choices=DIFFICULTIES, help='for random: how good its team is and how well it plays')
    p.add_argument('--team', choices=TEAMS, help='for random: only how good its team is, see: list')
    p.add_argument('--skill', choices=SKILLS, help='how far the AI thinks')
    p.add_argument('--stats', choices=STATS, help='how good its Pokemon are, see: list')
    p.add_argument('--store', type=int, nargs='?', const=0, metavar='HOW MANY',
                   help='for random: many teams on the Pico, so it does not need this computer (%d, or %d for champion)'
                   % (team_store.TEAMS, team_store.BEST))
    p.add_argument('--latest', action='store_true', help="for random: get this month's statistics for strong teams first")
    p.add_argument('--restart', action='store_true', help='for gauntlet: start from Brock again')
    args = p.parse_args()
    try:
        lab.check(args)
    except ValueError as e:
        p.error(str(e))
    if args.opponent == 'list':
        list_trainers()
    elif args.opponent == 'review':
        review_file(args.file)
    else:
        try:
            change = lab.choose(args)
        except ValueError as e:
            sys.exit(str(e))
        watch(change)


if __name__ == '__main__':
    try:
        main()
    except KeyboardInterrupt:
        print('\nStopped.')
