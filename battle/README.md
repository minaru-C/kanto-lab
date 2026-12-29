# Link battles against an AI

The Game Boy and our side each work out every turn for themselves, so the battle engine here has to agree
with Pokemon Red exactly. `sync_test.py` checks that by playing whole battles on the real ROM.

Setting up and playing is explained in the [main README](../README.md). This page is for working on the code.

## Files

| File | What it is |
| --- | --- |
| `../pico/gen1_battle.py` | Swaps parties and choices with the Game Boy |
| `../pico/gen1_duel.py` | Keeps the engine in step with the game, and answers with the AI's choices |
| `../pico/gen1_teams.py` | Brings the teams stored on the Pico, and works out their stats for any level |
| `../pico/gen1_gauntlet.py` | Brings the trainers of the gauntlet one after the other, and remembers how far the player is |
| `../pico/engine.bin` | The engine and the AI as machine code for the Pico, made from `native/box.zig` |
| `../pico/pico_engine.py` | Loads and calls `engine.bin` |
| `../pico/web.py`, `../pico/wifi.py` | The page that the Pico serves by itself, and its Wi-Fi |
| `../pico/page.gz`, `../pico/icon.png` | That page and its picture for the home screen, made by `make_page.py` |
| `on_pico.js` | What `kanto_lab_UI.py` does, in the browser, for that page |
| `make_page.py` | Packs `../kanto_lab_UI.html`, `on_pico.js`, `native/box.wasm` and their data into `page.gz`, and draws `icon.png` |
| `lab.py` | What `play.py` and the web page share: sets the Pico's opponent, follows and saves the battles, looks back at them |
| `play.py` | All of that in a terminal |
| `trading.py` | Makes the Pokemon that the Pico offers for a trade, and finds out who was traded for whom |
| `../kanto_lab_UI.py` | Battles and trades on a web page. It only needs Python itself, and answers only this computer |
| `../kanto_lab_UI.html` | The page |
| `opponents.py` | The trainers, the difficulties, the skill levels, and how good the Pokemon are (`--stats`) |
| `legal.py` | What each Pokemon can know at which level, and the lowest level it can have |
| `legal_data.json` | Its data for Red, Blue and Yellow, made by `make_legal_data.py` from PokeAPI's tables |
| `random_teams.py` | Makes random teams the way Pokemon Showdown does for its Gen 1 Random Battles |
| `random_sets.json` | Its moves and levels for 146 Pokemon, unchanged from Pokemon Showdown (MIT license) at c211813 |
| `strong_teams.py` | Makes teams of what good players use together, and finds the best of many with the AI |
| `usage.json` | Which Pokemon, moves and teammates they use, made by `make_usage.py` from Smogon's statistics |
| `team_store.py` | Makes many teams, or the gauntlet, packs them and copies them to the Pico |
| `review.py` | Works out the chance to win before each choice of a saved battle |
| `battle_link.py` | Follows the Pico's battles for `lab.py`, with the Pico's own code |
| `native/box.zig` | The engine and the AI in one small library, the same source for the Pico, the Mac and browsers |
| `native/box.wasm` | It for browsers |
| `native/mac_engine.py` | Calls that library on the Mac |
| `native/get_engine.sh` | Downloads [pkmn/engine](https://github.com/pkmn/engine) (MIT license), commit 0d7a6e3, and applies the patch |
| `one-gameboy.patch` | Five small changes so the engine always follows the one real Game Boy |
| `sim/` | The Game Boy emulator used for testing, and the trade tests (`sim/suite.py`) |

The AI plays the battle on 3,000 times with its own dice and picks what wins most often. It never looks at the
real random numbers, though they are on the cable. On the Pico that took between half a second (three against
three) and 1.2 seconds (six against six), and it starts while the player is still choosing.

It is a Monte Carlo tree search: for the next few turns it remembers what worked best for each side against the
other, and beyond that both sides play mostly at random. Easier opponents play fewer battles in their head.
Things that were measured, each in hundreds of battles between random level 100 teams:

- The tree wins 56% against the same number of battles without a tree.
- 1,000 battles are nearly as good as 3,000, and 20 times more than 3,000 would add only a few percent.
- A team 10% higher in level is worth more than any of that.

## Which teams are possible

`legal.py` replays every life a Pokemon can have, level by level: where it was caught and with which moves, what it
learned at each stage, and when it evolved. A set of moves is possible if one of those lives ends with all of them. So
it also finds moves that do not go together, like Tackle and Growl on Eevee: one is from Red and one from Yellow.
`build_team()` refuses anything else.

Events and Pokemon Stadium outside Japan count. Moves that need a trip to Gen 2 games do not. The data for Red is the
same as on the cartridge, which `legal_test.py` checks, and the levels and moves for Yellow are the same as in the
[pret](https://github.com/pret/pokeyellow) disassembly. `max` gives 25,600 stat experience from vitamins and one point
for each point of experience since the lowest level the Pokemon can be caught at. Real battles give more than that.

## Tests

    python3 legal_test.py                    # are our teams possible? This one needs no ROM
    python3 sync_test.py 100                 # random battles, compared at the start of every turn
    python3 sync_test.py 40 --with Fly,Dig   # every Pokemon knows one of these moves
    python3 sync_test.py 40 --slow           # with attack animations, as on a real Game Boy
    python3 sync_test.py 40 --switch 0.4     # switch Pokemon more often
    python3 session_test.py                  # running away, rematches, a slow AI, a noisy wire
    python3 box_test.py                      # a small party against the AI, random teams, watching on the Mac, trouble
    python3 ui_test.py                       # the web page's program: battles, trades, a pulled cable
    python3 whole_test.py                    # the Pico's whole program, with phones that keep asking. Is any byte late?
    python3 page_test.py                     # does the Pico's page do the same as our programs? Only on a Mac
    cd sim && python3 suite.py               # trades still work

The others need your own copy of the English Pokemon Red as `red.gb` and a save from it as `red.sav`, both in the main
folder, or their paths in `RED_ROM` and `RED_SAV`. The save must have the Pokedex. The tests only read them. Git
ignores these files: never publish them. The emulator is built with `clang` the first time.

## Rules for our team

- No Counter, Mimic, Metronome, Mirror Move or Transform. On the player's Game Boy, our Counter depends on
  where the player's cursor has been, and the cable does not tell us that. The others can turn into Counter.
- Keep one PP in every move while there is something else to do. The game does not count our PP, so its
  Disable can pick a move we have used up. `gen1_duel.py` does this by itself.

The player's Pokemon can have any move.

## Timing on the Pico

While the two sides swap teams, the Game Boy sends a byte every 430 microseconds or so and does not wait. The swap
starts right after a few zeros, without any other sign. So `main.py` does nothing but listen after a zero: a memory
clean-up (7 ms) or an answer to the Mac at that moment would garble the swap. The emulator tests cannot show this.

The memory is only cleaned up when there is time for it: after a long pause, or once a second between two bytes. Nothing
in the main loop may use memory in every pass. Even 16 bytes would fill all of it within seconds.

Wi-Fi works in interrupts, which can come at any moment. So `main.py` turns them off after a zero, until the swap is over
or for a tenth of a second if none begins. `whole_test.py` checks that this is so for every byte of a swap, and that
they are never off for more than two seconds: it is 1.2 at most.

Before a swap the bytes come every 15 ms, so `main.py` only does one thing before it looks at the Game Boy again: one
command for the page, or one part of an answer, or a clean-up. All commands of a request at once took longer than that.
On the real Pico the longest step of the web server takes 10 ms and a clean-up 12 ms, with a phone on the page. Recorded
signals on spare pins then got every answer in time: 28 swaps, and a whole trade and battle. That is also so while an
iPhone has the page open in its small window and keeps looking for the internet.

## The page on the Pico

The Pico has little memory and little time for it, so it only does two things. It hands out `page.gz` in small parts, and
it answers `POST /ask`, a list of the same one-line commands as over USB, with a list of answers. Everything else happens
in the browser, where `on_pico.js` takes the place of `kanto_lab_UI.py`: what a Pokemon can learn, making teams, following
battles with the engine as WebAssembly, and looking back at them. `page_test.py` checks that both give the same.

After a change in the page, in `on_pico.js` or in the data, run `python3 make_page.py` and copy `page.gz` to the Pico.

- In the Pico's own network it is also the name server, and every name leads to itself. A phone that joins asks for a page
  it knows, such as `captive.apple.com`. The Pico sends it on to its own page, and so the phone opens that by itself.
  In a network at home the Pico does none of this.
- Only pages under the Pico's own address get answers, so other web pages that are open on the phone cannot get in.
- `WIFI` and `WIRES` only work over USB.
- An answer has to stay under about 2.6 KB. The Pico has 8 KB for everything on its way, and when that is full, sending
  stops the whole program.

## Build the engine

The Pico's `engine.bin` is included. Build it yourself to change the AI, or to watch battles and run the tests on
your computer. You need [Zig](https://ziglang.org/download/) 0.18.0-dev.1708 or newer (tested with
0.18.0-dev.1936):

    sh battle/native/get_engine.sh
    python3 battle/native/build.py           # or ZIG=/path/to/zig python3 battle/native/build.py
