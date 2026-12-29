# Kanto Lab

**Kanto Lab is the first AI opponent we know of for link battles with a real Gen 1 Pokemon cartridge, and one _that
thinks ahead_: a $7 Raspberry Pi Pico 2 W that plays out up to 3,000 possible battles before every choice it makes. It
trades Pokemon, too.**

It plugs into a Game Boy's link port. You walk up to the Cable Club attendant, choose COLOSSEUM or TRADE CENTER, and
the Pico is the trainer on the other side. You need no second Game Boy and no internet, and once it is set up, no
computer either. **The game is not modified in any way.**



https://github.com/user-attachments/assets/d28ac308-81c0-4861-883e-4409f979fe87


## An AI _that thinks ahead_

![The Pico withdraws Kadabra before Charizard can hit it](media/smart-move.gif)

**It saw the hit coming.** This is a real battle on a Game Boy Color, with the Pico on a wall charger. Charizard is
about to attack, and one hit could knock out Kadabra. The Pico pulls Kadabra out in time. Five turns later Kadabra
comes back and knocks out Gengar.

Before every choice, the Pico plays the battle on in its head, up to 3,000 times. It tries its moves and switches
against yours, and picks what wins most often. This is called Monte Carlo tree search, and programs that play Go use
it too.

- **It thinks on the Pico itself**, for about a second, and starts while you are still choosing.
- **It does not cheat.** Your choice and the game's real random numbers both come over the cable, but **the AI never
  gets to see either of them before it decides.** It does know your whole team, because the game sends it before the
  battle.
- **Thinking ahead pays off.** In simulated battles between random level 100 teams, it won 69% of the three-on-three
  and 77% of the six-on-six battles against a simple AI, written for that test, that only looks at the current turn.
- **You choose how good it is:** easy, normal, hard or expert.
- **It can show you what you missed.** With a computer connected, you see how likely you were to win before each
  choice, and where another choice was better.

## It trades too

![A Haunter from the Pico arrives on an Analogue Pocket and evolves into Gengar](media/trade.gif)

**Trade evolutions, without a second Game Boy.** To the game this is an ordinary trade, so the Haunter that the Pico
sends becomes a Gengar. In Gen 1, Kadabra, Machoke and Graveler evolve this way too.

You build the Pokemon on a page on your phone or computer:

- **Any of the 151**, including Mew and the ones your version does not have
- Any level from 2 to 100, and any four moves
- Its DVs: random, perfect, your own, or the ones that make it shiny if it ever gets to Gold, Silver or Crystal
- Its stat experience, and its trainer's name and ID

The Pico remembers the Pokemon even without power, so the trade itself needs no computer. It is also a quick way to
get a team for a battle: the Charizard and the Gengar in the battle above came from the Pico.

## What makes it different

As far as we know, Kanto Lab is:

1. **The first AI you can battle over the link cable with a real Gen 1 cartridge**
2. **The first link cable opponent for Gen 1 or 2 _that thinks ahead_**, by playing the battle out instead of scoring
   its moves for the current turn

We searched GitHub and the web in December 2026. Most projects like this only trade, some connect two people online,
and the one other AI battler we found is for Gen 2 (see [similar projects](#similar-projects)). If you know an earlier
one, please open an issue, and we will correct this and link to it.

It also brings together:

- **Battles and trades for Gen 1, in one small box**
- **A battle engine that matches the cartridge, bugs included.** Both sides of a link battle work out every turn alone,
  so one wrong number would break it. In 416 test battles against the original game in an emulator, all of the more
  than 20,000 turns matched.
- **Opponents that are possible in the real games:** 16 trainers, from your rival to the Champion, and endless random
  teams in five difficulties, with only Pokemon and moves you could have yourself. At the highest one, the AI tests its
  own teams before it battles you.
- **Parts anyone can get.** It runs on a $7 Pico 2 W, and everything here is open source.

**Status:** it works, but it is young. It has traded and battled with one real Gen 1 cartridge, and has played
thousands of turns against the original English Red in an emulator without getting out of step.

## Old and new hardware

It works with original hardware, and with modern handhelds that play original cartridges. The same Pokemon Red
cartridge and the same original link cable were used here:

| Game Boy Color | Analogue Pocket |
| --- | --- |
| ![A battle on a Game Boy Color](media/game-boy-color.jpg) | ![A traded Haunter that became Gengar on an Analogue Pocket](media/analogue-pocket.jpg) |
| A battle against the Pico | A trade with the Pico |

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
       python3 -m mpremote cp pico/*.py pico/engine.bin pico/page.gz pico/icon.png : + reset

3. Check the wiring. Start this, then talk to the Cable Club attendant:

       python3 pico_link.py wires

## Battle

Choose who the Pico plays as: on a page that the Pico serves by itself, on a page on your computer, or in a terminal.
The Pico remembers that, even without power.

### On your phone, tablet or computer, from the Pico itself

The Pico makes its own Wi-Fi network, called Kanto Lab, and serves a page there. You need no app, no internet, and no
computer after the first time. To get the password, connect the Pico to your computer once and run:

    python3 pico_link.py wifi

It says which network to join. Then the page opens by itself in a small window, like the page of a hotel's Wi-Fi. If it
does not, open `http://192.168.4.1` in your browser. Some Samsung phones never open such a window for this address.

The small window is fine for choosing an opponent, but it may forget your battles when it closes. To keep them, use your
browser:

- **iPhone, iPad, Mac:** tap Cancel, then Use Without Internet, and open `http://192.168.4.1`. After that the window does
  not open by itself any more, until you turn on Auto-Login in the settings of this Wi-Fi network.
- **Android:** choose "Use this network as is" in the window's menu, and open `http://192.168.4.1`.

You can also put the page on your home screen, from the browser's share button or menu. On an iPhone that icon may keep
its own battles, apart from Safari's.

The page chooses opponents, shows the battle while it goes on, and makes Pokemon to [trade](#trade). You can open it on
several devices, also in the middle of a battle. Your browser does the work: it follows the battle, looks back at it
afterwards, and saves it on that device while the page is open. Only new random teams need a computer, but the Pico can
[store 1,000 of them](#new-teams-without-the-computer).

The Pico can also join your Wi-Fi at home, so that your phone keeps its internet:

    python3 pico_link.py wifi home      # asks for the name and the password, and stores them only on the Pico
    python3 pico_link.py wifi own       # its own network again
    python3 pico_link.py wifi off       # no Wi-Fi

It only sees 2.4 GHz networks. If it cannot get in, it makes its own network after 40 seconds. Everybody in the same
network can open the page, so use a network you trust. The page cannot show or change the Wi-Fi settings: that takes the
USB cable. The Pico stores the passwords unencrypted.

### On a web page on your computer

    python3 kanto_lab_UI.py

This opens Kanto Lab in your browser. Pick an opponent there, sit down at the table in the game, and watch the battle:
both teams' HP, every choice, and afterwards how likely you were to win and where another choice was better. The page
does what the commands below do, you can make a team of your own there, and it is where you [trade](#trade). It fits a
small touchscreen too.

The page runs on your computer, only your computer can open it, and it needs no internet. Only one program can use the
Pico at a time, so stop `play.py` first. Watching needs the engine built for your computer, see
[battle/README.md](battle/README.md). Choosing an opponent does not, except for the difficulty Champion.

### In a terminal

    python3 battle/play.py list                 # 16 trainers from the game, from your rival to the Champion
    python3 battle/play.py brock                # battle Brock, with his team from the game
    python3 battle/play.py misty --level 10     # her team, but its strongest Pokemon is level 10
    python3 battle/play.py brock --skill expert # easy, normal, hard or expert
    python3 battle/play.py brock --stats max    # better Pokemon, see below
    python3 battle/play.py random               # a new random team for every battle, a surprise until you see it
    python3 battle/play.py random --difficulty hard --size 3 --level 50     # three Pokemon at level 50
    python3 battle/play.py random --difficulty hard --store     # 1,000 teams on the Pico, see below
    python3 battle/play.py gauntlet             # Brock to the champion, one after the other, see below
    python3 battle/play.py                      # your own team, from the web page or TEAM at the top of battle/lab.py

The Pico only gets Pokemon that you could have yourself in the English Red, Blue and Yellow. Every Pokemon has a
level at which it can exist, and moves it can know by then from its level, TMs and HMs, together. So Brock's team
cannot go below level 7, and at level 10 it is only a Geodude, because no Onix is that weak. Some that look wrong are
right: someone in Cinnabar trades you an Electrode for a Raichu, at the level of your Raichu. If your own team has
something these games cannot give, you are told so, but you can battle with it.

`--difficulty` is for random teams. It sets how good the team is and how well the AI plays:

| `--difficulty` | Team | AI | A strong player wins |
| --- | --- | --- | --- |
| `easy` | any Pokemon, and the strong ones have lower levels | easy | 99% |
| `normal` | strong Pokemon that go well together | normal | 80% |
| `hard` | the same | hard | 50% |
| `expert` | the same | expert | 25% |
| `champion` | the best of 24 such teams, after the AI has tried them all | expert | 15% |

The last column is rounded, from at least 180 simulated battles for each. The player was an expert AI too, with random
fully evolved Pokemon at the same level. Your own chances depend on your team and on you. Set `--level` to the level of
your own strongest Pokemon. You can also set the two apart, with `--team` and `--skill`: `python3 battle/play.py list`
explains them.

Strong teams come from what good players use in Pokemon Showdown's most played Gen 1 format, and which Pokemon they put
together. For the best ones the AI plays each team against ten others in its head and keeps the one that does best.
That one beats the others about 6 times in 10. It does not know your team when it chooses. All of this happens on your
computer, so leave `play.py` or the web page running to get a new team after every battle, or store many teams on the
Pico as below. `champion` also needs the engine built for your computer, see [battle/README.md](battle/README.md).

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

### The gauntlet

`play.py gauntlet` puts 13 trainers on the Pico: the eight gym leaders, the Elite Four and the champion, with their teams
from the game. Beat one, sit down again, and the next one is there. It works without the computer, and the Pico
remembers how far you are when you unplug it.

- Lose to a gym leader and you try again. Lose to the Elite Four or the champion and you start again at Lorelei, as in
  the game. Running away counts as a loss. A battle that is cut off does not count.
- Your Pokemon are healed before every battle, because the Cable Club always does that.
- They have the levels from the game, 14 for Brock's best Pokemon up to 65 for the champion's. `--level 50` gives the
  strongest Pokemon of every trainer that level. You can change that on the way and keep your place.
- `play.py gauntlet` goes on where you were, also after you played somebody else. `--restart` starts at Brock again.

The gym leaders are easy for a good team, and the Elite Four is not. In simulated battles at level 50, with an expert AI
as the player and six random fully evolved Pokemon, it won every battle against the gym leaders, but only about half
against Agatha and two of three against the champion.

### New teams without the computer

`--store` makes 1,000 different teams (200 for `champion`) and copies them to the Pico. From then on it brings a new one
to every battle by itself, also on a USB charger, and it remembers where it was when you unplug it. Without `--size` and
`--level` it brings as many Pokemon as you did last time, up to your highest level then. The teams can battle at any
level from 50 up. If you play below that, store some with your `--level`.

`python3 battle/play.py stored` goes back to these teams after you played somebody else. Add `--latest` to `--store` to
get the newest month of Smogon's statistics first. That is worth it once or twice a year: Gen 1 hardly changes.

## Look back at a battle

If you leave the web page or `play.py` running, it shows both teams' HP every turn and saves each battle. That needs
the engine built for your computer, see [battle/README.md](battle/README.md). When the battle is over, it shows how
likely you were to win before each choice, and where another choice was better:

      7   63% [#############.......] GROWL, but SCRATCH was better: this left you 41%

`python3 battle/play.py review` shows the last battle again. The percentages are what the AI thinks would happen
if both sides play on as well as it does. In 2,000 test battles between two AIs they were right within a few
points: when it said 70%, that side won 68%.

The Pico's team cannot have Counter, Mimic, Metronome, Mirror Move or Transform. Yours can have anything.

## Trade

    python3 kanto_lab_UI.py

Open Trade on this page or on the [Pico's own](#on-your-phone-tablet-or-computer-from-the-pico-itself), make a Pokemon and put it on the Pico, then choose TRADE CENTER in the game. The page takes you
through the steps on the Game Boy, and shows who you gave and what you got.

- **Trades are real: the Pokemon you give away is gone.** Try it with one you do not mind losing.
- The Pico offers the same Pokemon every time, until you put another one on it.
- Unlike the teams for battles, a Pokemon to trade can have any moves at any level. The page says so if Red, Blue and
  Yellow could not give you one like it.

The older trade page still works: `python3 -m streamlit run mon_trade_UI.py`. Stop `kanto_lab_UI.py` before you
start it.

## How it works

In a link battle the two Game Boys never send each other what happens. They share a list of random numbers, swap
one choice per turn, and each works out the rest alone. So the Pico has to calculate every turn exactly as the
cartridge does, bugs included. If it is wrong once, the two sides see different battles.

- `pico/main.py` talks to the link port with the Pico's PIO.
- `pico/web.py` and `pico/wifi.py` serve the page. The Game Boy always comes first: Wi-Fi waits while the two sides swap
  their teams.
- `pico/gen1_trade.py` and `pico/gen1_battle.py` are the link protocol.
- `pico/gen1_duel.py` keeps the engine in step with the game and answers with the AI's choice.
- `pico/engine.bin` is [pkmn/engine](https://github.com/pkmn/engine) with a small AI on top, as machine code that
  runs from the Pico's memory. A turn takes about 23 microseconds. The AI plays the battle on up to 3,000 times
  with its own dice and picks what wins most often (Monte Carlo tree search). It does not look at the real random
  numbers or at what you chose. It does know your whole team, because the game sends it before the battle.

If the Pico does get out of step, it runs from the battle, so your game is not stuck.

## Not tested yet

- Any handheld other than the Game Boy Color and the Analogue Pocket
- Blue, Yellow, Green and versions in other languages
- Modified games that run the link port at double speed
- Computers other than a Mac with Apple silicon
- Trades of a Pokemon made on the new web pages, with a real Game Boy. Battles with the Pico's own page on a phone work
  there.
- The small window that opens the Pico's page by itself, on real phones. So far it only opened in a simulation.
- The plain Pico 2, without Wi-Fi. It should work, but without that page.

## Similar projects

- [Pokemon Crystal Battle Trainer](https://github.com/cycalo/Flipper-Zero-Game-Boy-Pokemon-Battle) lets a Flipper
  Zero battle Gen 2 games with an AI of its own.
- [Flipper Zero Game Boy Pokemon Trading](https://github.com/kbembedded/Flipper-Zero-Game-Boy-Pokemon-Trading)
  trades with Gen 1 and 2 games.
- [Pokemon GB Online Trades and Battles](https://github.com/Lorenzooone/PokemonGB_Online_Trades_and_Battles) connects
  two people with real Gen 1 or 2 games over the internet.
- [ESP32 Game Boy Pokemon Trading](https://github.com/dhenriquez/ESP32-Game-Boy-Pokemon-Trading) trades with Gen 1
  and 2 games, from a web page over its own Wi-Fi.

## Credits and license

Kanto Lab was designed, built and tested on real hardware by [minaru-C](https://github.com/minaru-C), with code and
text written together with Claude, Anthropic's AI assistant. The opponent you battle is not Claude: it is a small
search program that runs entirely on the Pico.

The battle engine is [pkmn/engine](https://github.com/pkmn/engine), and what is known about the link protocol owes
a lot to the [pret](https://github.com/pret/pokered) disassembly. This project is under the [MIT license](LICENSE).
The random teams use the Gen 1 sets and rules of [Pokemon Showdown](https://github.com/smogon/pokemon-showdown)
(MIT license), and what each Pokemon can learn and where it is found comes from [PokeAPI](https://github.com/PokeAPI/pokeapi)
(BSD license). Their licenses and those of the parts inside `engine.bin`, `box.wasm` and `page.gz` are in [licenses](licenses). The strong teams
use [Smogon's usage statistics](https://www.smogon.com/stats/) for November 2026, which are
[in the public domain](https://github.com/pkmn/smogon).

This is an unofficial fan project. It is not connected to or approved by Nintendo, Game Freak, Creatures or The
Pokemon Company, whose trademarks belong to them. It contains no game code. Please do not ask for ROMs or saves.
