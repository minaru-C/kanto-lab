# Link battles against an AI

The Game Boy and our side each work out every turn for themselves, so the battle engine here has to agree
with Pokemon Red exactly. `sync_test.py` checks that by playing whole battles on the real ROM.

Setting up and playing is explained in the [main README](../README.md). This page is for working on the code.

## Files

| File | What it is |
| --- | --- |
| `../pico/gen1_battle.py` | Swaps parties and choices with the Game Boy |
| `../pico/gen1_duel.py` | Keeps the engine in step with the game, and answers with the AI's choices |
| `../pico/engine.bin` | The engine and the AI as machine code for the Pico, made from `native/box.zig` |
| `../pico/pico_engine.py` | Loads and calls `engine.bin` |
| `play.py` | Sets the Pico's opponent, shows and saves the battles, looks back at them |
| `opponents.py` | The trainers and the skill levels |
| `random_teams.py` | Makes random teams the way Pokemon Showdown does for its Gen 1 Random Battles |
| `random_sets.json` | Its moves and levels for 146 Pokemon, unchanged from Pokemon Showdown (MIT license) at c211813 |
| `review.py` | Works out the chance to win before each choice of a saved battle |
| `battle_link.py` | Follows the Pico's battles for `play.py`, with the Pico's own code |
| `native/box.zig` | The engine and the AI in one small library, the same source for the Pico and the Mac |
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

## Tests

    python3 sync_test.py 100                 # random battles, compared at the start of every turn
    python3 sync_test.py 40 --with Fly,Dig   # every Pokemon knows one of these moves
    python3 sync_test.py 40 --slow           # with attack animations, as on a real Game Boy
    python3 sync_test.py 40 --switch 0.4     # switch Pokemon more often
    python3 session_test.py                  # running away, rematches, a slow AI, a noisy wire
    python3 box_test.py                      # a small party against the AI, random teams, watching on the Mac, trouble
    cd sim && python3 suite.py               # trades still work

They need your own copy of the English Pokemon Red as `red.gb` and a save from it as `red.sav`, both in the main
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

## Build the engine

The Pico's `engine.bin` is included. Build it yourself to change the AI, or to watch battles and run the tests on
your computer. You need [Zig](https://ziglang.org/download/) 0.18.0-dev.1708 or newer (tested with
0.18.0-dev.1936):

    sh battle/native/get_engine.sh
    python3 battle/native/build.py           # or ZIG=/path/to/zig python3 battle/native/build.py
