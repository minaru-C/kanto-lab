"""The engine and AI from box.zig on the computer, called the same way as pico/pico_engine.py on the Pico."""
import ctypes, pathlib


class Engine:
    def __init__(self, path=pathlib.Path(__file__).parent / 'box.dylib'):
        if not pathlib.Path(path).exists():
            raise SystemExit('To watch battles or get the best teams, first build the engine for this computer. See battle/README.md.')
        self.box = ctypes.CDLL(str(path)).box
        self.box.restype, self.box.argtypes = ctypes.c_size_t, (ctypes.c_size_t, ctypes.c_void_p)

    def call(self, op, *args):
        at = [a if isinstance(a, int) else ctypes.addressof((ctypes.c_char * len(a)).from_buffer(a)) for a in args]
        return self.box(op, (ctypes.c_size_t * 8)(*at)) & 0xFFFFFFFF
