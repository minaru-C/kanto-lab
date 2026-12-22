"""Load engine.bin on the Pico (MicroPython) and call it."""
import array
import micropython
import uctypes


@micropython.asm_thumb
def _call(r0, r1, r2):
    data(2, 0x4790)                     # blx r2


class Engine:
    def __init__(self, path="engine.bin"):
        with open(path, "rb") as f:
            magic, size, fixes = (lambda h: (h[:4], int.from_bytes(h[4:8], "little"), int.from_bytes(h[8:12], "little")))(f.read(12))
            if magic != b"PKMN":
                raise ValueError("not an engine file")
            table = array.array("I", bytes(4 * fixes))
            f.readinto(table)
            self.code = bytearray(size)         # must stay referenced: this is where it runs
            f.readinto(self.code)
        base = uctypes.addressof(self.code)
        words = uctypes.struct(base, {"w": (uctypes.ARRAY | 0, uctypes.UINT32 | size // 4)}).w
        for at in table:
            words[at // 4] += base
        self.entry = base | 1                   # odd address = Thumb code
        self.args = array.array("I", bytes(32))
        self.args_at = uctypes.addressof(self.args)

    def call(self, op, *args):
        for i, v in enumerate(args):
            self.args[i] = v if isinstance(v, int) else uctypes.addressof(v)
        return _call(op, self.args_at, self.entry)
