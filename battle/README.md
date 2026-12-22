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
| `play.py` | Sets the Pico's team, shows and saves the battles |
| `battle_link.py` | Follows the Pico's battles for `play.py`, with the Pico's own code |
| `native/box.zig` | The engine and the AI in one small library, the same source for the Pico and the Mac |
| `native/mac_engine.py` | Calls that library on the Mac |
| `native/get_engine.sh` | Downloads [pkmn/engine](https://github.com/pkmn/engine) (MIT license), commit 0d7a6e3, and applies the patch |
| `one-gameboy.patch` | Five small changes so the engine always follows the one real Game Boy |
| `sim/` | The Game Boy emulator used for testing, and the trade tests (`sim/suite.py`) |

The AI plays the battle on 3,000 times with its own dice and picks what wins most often. It never looks at the
real random numbers, though they are on the cable. On the Pico that takes about half a second for a small team
and under two seconds for six against six, and it starts while the player is still choosing.

## Tests

    python3 sync_test.py 100                 # random battles, compared at the start of every turn
    python3 sync_test.py 40 --with Fly,Dig   # every Pokemon knows one of these moves
    python3 sync_test.py 40 --slow           # with attack animations, as on a real Game Boy
    python3 sync_test.py 40 --switch 0.4     # switch Pokemon more often
    python3 session_test.py                  # running away, rematches, a slow AI, a noisy wire
    python3 box_test.py                      # a small party against the AI, watching on the Mac, and trouble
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

## Build the engine

The Pico's `engine.bin` is included. Build it yourself to change the AI, or to watch battles and run the tests on
your computer. You need [Zig](https://ziglang.org/download/) 0.18.0-dev.1708 or newer (tested with
0.18.0-dev.1936):

    sh battle/native/get_engine.sh
    python3 battle/native/build.py           # or ZIG=/path/to/zig python3 battle/native/build.py
