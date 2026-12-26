# Kanto Lab

A battle box for Gen 1 Pokemon games: a Raspberry Pi Pico 2 W that plugs into a Game Boy's link port and plays link
battles against you, with its own AI. No second Game Boy and no computer. It can also trade you a Pokemon.

You walk up to the Cable Club attendant with your own cartridge, choose COLOSSEUM, sit down, and the Pico is the
trainer on the other side. The game is not modified in any way.

![The Pico withdraws Kadabra before Charizard can hit it](media/smart-move.gif)

**It saw the hit coming.** This is a real battle on a Game Boy Color, with the Pico on a wall charger. Before every
choice it plays the battle out up to 3,000 times, and here it pulls Kadabra out before Charizard attacks. Five turns
later Kadabra comes back and knocks out Gengar.

<!-- Demo video: drag demo.mp4 into GitHub's README editor and put the link it makes in place of this line. -->

**Status:** it works, but it is young. It has traded and battled with one real Gen 1 cartridge, and has played
thousands of turns against the original English Red in an emulator without getting out of step.

## Old and new hardware

It works with original hardware, and with modern handhelds that play original cartridges. The same Pokemon Red
cartridge and the same original link cable were used here:

| Game Boy Color | Analogue Pocket |
| --- | --- |
| ![A battle on a Game Boy Color](media/game-boy-color.jpg) | ![A traded Haunter that became Gengar on an Analogue Pocket](media/analogue-pocket.jpg) |
| A battle against the Pico | A trade with the Pico. The Haunter it sent evolved on arrival, as in any trade. |

## What you need

- Raspberry Pi Pico 2 W
- A 4-channel two-way level shifter based on BSS138 transistors, such as Adafruit 757. The Game Boy uses 5 V and
  the Pico only survives 3.3 V, so this is not optional.
- A Game Boy link cable to cut, or a link port breakout
- A few wires, and a multimeter to find out which wire of the cable is which

## Wiring

<img src="media/box.jpg" width="400" alt="The Pico 2 W and the level shifter on a prototype board, with wires to the link cable">

| Link port | Signal | Shifter, 5 V side | Shifter, 3.3 V side | Pico |
| --- | --- | --- | --- | --- |
| 1 | 5 V from the Game Boy | HV | LV | 3V3 (pin 36) |
| 2 | Data out of the Game Boy | B1 | A1 | GP0 |
| 3 | Data into the Game Boy | B2 | A2 | GP1 |
| 5 | Clock | B4 | A4 | GP2 |
| 6 | Ground | GND | GND | GND |

Pin 4 is not used.

- **Never connect HV to the Pico's 3.3 V.** HV only gets the Game Boy's 5 V, and LV only gets the Pico's 3.3 V.
- **Do not trust wire colors.** They differ between cables, and data out and data in cross over inside many of
  them. Measure from the plug to the wire.
- Some cables leave out the 5 V wire. Then the shifter has no power on that side and nothing works.
- Make sure no two wires touch, not even unused ones.

## Put the program on the Pico

1. Install [MicroPython for the Pico 2 W](https://micropython.org/download/RPI_PICO2_W/) (tested with 1.29.0).
2. On the computer, in this folder:

       python3 -m pip install -r requirements.txt
       python3 -m mpremote cp pico/*.py pico/engine.bin : + reset

3. Check the wiring. Start this, then talk to the Cable Club attendant:

       python3 pico_link.py wires

## Battle

Choose who the Pico plays as. It remembers that, even without power:

    python3 battle/play.py list                 # 16 trainers from the game, from your rival to the Champion
    python3 battle/play.py brock                # battle Brock, with his team from the game
    python3 battle/play.py misty --level 10     # her team, but its strongest Pokemon is level 10
    python3 battle/play.py brock --skill expert # easy, normal, hard or expert
    python3 battle/play.py brock --stats max    # better Pokemon, see below
    python3 battle/play.py random               # a new random team for every battle, a surprise until you see it
    python3 battle/play.py random --size 3 --level 5 --skill easy
    python3 battle/play.py                      # your own team, TEAM at the top of that file

The Pico only gets Pokemon that you could have yourself in the English Red, Blue and Yellow. Every Pokemon has a
level at which it can exist, and moves it can know by then from its level, TMs and HMs, together. So Brock's team
cannot go below level 7, and at level 10 it is only a Geodude, because no Onix is that weak. Some that look wrong are
right: someone in Cinnabar trades you an Electrode for a Raichu, at the level of your Raichu. If your own team has
something these games cannot give, `play.py` says so, but you can battle with it.

`--stats` changes how good the Pokemon themselves are:

| `--stats` | DVs | Stat experience ("EVs") |
| --- | --- | --- |
| `trainer` (normal) | average, like the trainers in the game | none |
| `wild` | random | none |
| `trained` | random | ten of every vitamin |
| `max` | all 15 | the most a Pokemon of that level can have |

It matters a lot. With the same three random Pokemon on both sides, `trained` won about 9 of 10 test battles against
`trainer`, and `max` about 19 of 20.

After that the Pico only needs power from any USB charger. In the game you need the Pokedex, or the attendant
will not let you in. Badges and levels do not matter.

## Look back at a battle

If you leave `play.py` running, it shows both teams' HP every turn and saves each battle. That needs the engine
built for your computer, see [battle/README.md](battle/README.md). When the battle is over, it shows how likely
you were to win before each choice, and where another choice was better:

      7   63% [#############.......] GROWL, but SCRATCH was better: this left you 41%

`python3 battle/play.py review` shows the last battle again. The percentages are what the AI thinks would happen
if both sides play on as well as it does. In 2,000 test battles between two AIs they were right within a few
points: when it said 70%, that side won 68%.

The Pico's team cannot have Counter, Mimic, Metronome, Mirror Move or Transform. Yours can have anything.

## Trade

    python3 -m streamlit run mon_trade_UI.py

Build a Pokemon on the page that opens and send it to the Pico, then choose TRADE CENTER in the game. Trades are
real: the Pokemon you give away is gone. Try it with one you do not mind losing. Close `play.py` first, because
only one program can use the Pico at a time.

## How it works

In a link battle the two Game Boys never send each other what happens. They share a list of random numbers, swap
one choice per turn, and each works out the rest alone. So the Pico has to calculate every turn exactly as the
cartridge does, bugs included. If it is wrong once, the two sides see different battles.

- `pico/main.py` talks to the link port with the Pico's PIO.
- `pico/gen1_trade.py` and `pico/gen1_battle.py` are the link protocol.
- `pico/gen1_duel.py` keeps the engine in step with the game and answers with the AI's choice.
- `pico/engine.bin` is [pkmn/engine](https://github.com/pkmn/engine) with a small AI on top, as machine code that
  runs from the Pico's memory. A turn takes about 23 microseconds. The AI plays the battle on up to 3,000 times
  with its own dice and picks what wins most often (Monte Carlo tree search). It does not look at the real random
  numbers. It does know your whole team, because the game sends it before the battle.

If the Pico does get out of step, it runs from the battle, so your game is not stuck.

## Not tested yet

- Battles on an Analogue Pocket. So far it has only traded there.
- Any other handheld, apart from the Game Boy Color
- Blue, Yellow, Green and versions in other languages
- Modified games that run the link port at double speed
- Computers other than a Mac with Apple silicon
- The plain Pico 2, without Wi-Fi. Wi-Fi is not used so far, so it may well work.

## Similar projects

- [Pokemon Crystal Battle Trainer](https://github.com/cycalo/Flipper-Zero-Game-Boy-Pokemon-Battle) lets a Flipper
  Zero battle Gen 2 games.
- [Flipper Zero Game Boy Pokemon Trading](https://github.com/kbembedded/Flipper-Zero-Game-Boy-Pokemon-Trading)
  trades with Gen 1 and 2 games.

## Credits and license

The battle engine is [pkmn/engine](https://github.com/pkmn/engine), and what is known about the link protocol owes
a lot to the [pret](https://github.com/pret/pokered) disassembly. This project is under the [MIT license](LICENSE).
The random teams use the Gen 1 sets and rules of [Pokemon Showdown](https://github.com/smogon/pokemon-showdown)
(MIT license), and what each Pokemon can learn and where it is found comes from [PokeAPI](https://github.com/PokeAPI/pokeapi)
(BSD license). Their licenses and those of the parts inside `engine.bin` are in [licenses](licenses).

This is an unofficial fan project. It is not connected to or approved by Nintendo, Game Freak, Creatures or The
Pokemon Company, whose trademarks belong to them. It contains no game code. Please do not ask for ROMs or saves.
