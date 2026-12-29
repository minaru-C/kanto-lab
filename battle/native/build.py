"""Build box.zig for this Mac (box.dylib), for the Pico (../../pico/engine.bin) and for browsers (box.wasm).

engine.bin is machine code that runs from wherever the Pico has room for it. The few places that hold an
absolute address are listed in front of it. They are found by building it for two addresses and comparing.
"""
import os, pathlib, struct, subprocess, sys, tempfile

HERE = pathlib.Path(__file__).parent
ZIG = os.environ.get('ZIG', 'zig')                # the Zig compiler, 0.18.0-dev.1708 or newer
MODE = sys.argv[1] if len(sys.argv) > 1 else 'ReleaseFast'
modules = ['--dep', 'pkmn', f'-Mroot={HERE}/box.zig', '--dep', 'build_options',
           f'-Mpkmn={HERE.parent}/engine/src/lib/pkmn.zig', f'-Mbuild_options={HERE}/options.zig']

if not (HERE.parent / 'engine').exists():
    sys.exit('Get the engine first: sh battle/native/get_engine.sh')


def run(*args):
    subprocess.run([ZIG, *map(str, args)], check=True)


def image(tmp, base):
    ld = tmp / f'{base:x}.ld'; ld.write_text((HERE / 'pico.ld').read_text().replace('BASE', hex(base)))
    elf, out = tmp / f'{base:x}.elf', tmp / f'{base:x}.bin'
    run('build-exe', '-target', 'thumb-freestanding-eabihf', '-mcpu=cortex_m33', '-O', MODE, '-fPIC', '-fstrip', '-fsingle-threaded',
        '-T', ld, f'-femit-bin={elf}', '-fentry=box', *modules)
    run('objcopy', '-O', 'binary', elf, out)
    return out.read_bytes()


run('build-exe', '-target', 'wasm32-freestanding', '-O', 'ReleaseSmall', '-fstrip', '-fsingle-threaded', '-fno-entry', '--export=box',
    '--export=__heap_base', f'-femit-bin={HERE}/box.wasm', *modules)
run('build-lib', '-dynamic', '-O', 'ReleaseFast', f'-femit-bin={HERE}/box.dylib', *modules)
with tempfile.TemporaryDirectory() as d:
    d = pathlib.Path(d)
    a, b = image(d, 0x20000000), image(d, 0x20010000)
a += bytes(-len(a) % 4); b += bytes(-len(b) % 4)
assert len(a) == len(b)
words = lambda x: struct.unpack('<%dI' % (len(x) // 4), x)
fix = []
for i, (x, y) in enumerate(zip(words(a), words(b))):
    if x != y:
        assert y - x == 0x10000 and 0x20000000 <= x < 0x20000000 + len(a) + 1, hex(i * 4)
        fix.append(i * 4)
relative = bytearray(a)
for i in fix:
    struct.pack_into('<I', relative, i, struct.unpack_from('<I', a, i)[0] - 0x20000000)
(HERE.parent.parent / 'pico/engine.bin').write_bytes(struct.pack('<4sII', b'PKMN', len(a), len(fix)) + struct.pack('<%dI' % len(fix), *fix) + relative)
print(f'{MODE}: {len(a)} bytes of code and tables, {len(fix)} addresses to fill in')
