#!/bin/sh
# Download the battle engine this project was tested with, and apply our five small changes to it.
set -e
cd "$(dirname "$0")/.."
git clone "${ENGINE_FROM:-https://github.com/pkmn/engine}" engine
cd engine
git checkout -q 0d7a6e3692fdb9a1b94f041069e7bb8c55cdde40
git apply ../one-gameboy.patch
echo "The engine is ready in battle/engine."
