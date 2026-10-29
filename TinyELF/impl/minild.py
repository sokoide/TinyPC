"""Link a deliberately small subset of real ELF ET_REL objects into ET_EXEC."""
import os
import struct
import sys
from pathlib import Path
from elf64 import ELF, EH, PH, RELA

BASE, TEXT = 0x40000000, 0x1000

def link(inputs, output):
    objects = [ELF(p) for p in inputs]
    image, locations, tables = bytearray(), {}, {}
    for oi, e in enumerate(objects):
        if e.h[1] != 1 or e.ph:
            raise ValueError('input must be ET_REL without program headers')
        for si, s in enumerate(e.sh):
            if s[2] & 2 and s[5]:
                if e.names[si] != '.text' or s[1] != 1 or s[2] != 6:
                    raise ValueError('only nonempty allocatable .text (AX) is supported')
                align = s[8] or 1
                if align > 4096 or align & (align-1):
                    raise ValueError('unsupported alignment')
                image.extend(b'\0' * (-len(image) % align))
                locations[oi, si] = len(image)
                image.extend(e.section(si))
            if s[1] == 2:
                tables[oi, si] = e.symbols(si)
            if s[1] in (4, 9) and not 0 <= s[7] < len(e.sh):
                raise ValueError('invalid relocation target')
    if not image:
        raise ValueError('empty text')
    def address(oi, sym):
        name, info, other, sec, value, size = sym
        if (oi, sec) not in locations or value > objects[oi].sh[sec][5]:
            raise ValueError('symbol outside supported .text: ' + name)
        return BASE + TEXT + locations[oi, sec] + value
    globals_ = {}
    for (oi, ti), symbols in tables.items():
        for sym in symbols[1:]:
            name, info, other, sec, value, size = sym
            if info >> 4 not in (0, 1):
                raise ValueError('weak/unique symbols are unsupported')
            if sec and info >> 4 == 1:
                if name in globals_:
                    raise ValueError('duplicate symbol: ' + name)
                globals_[name] = address(oi, sym)
    if '_start' not in globals_:
        raise ValueError('missing global _start')
    for oi, e in enumerate(objects):
        for si, s in enumerate(e.sh):
            if s[1] not in (4, 9):
                continue
            if (oi, s[7]) not in locations:
                if s[5]:
                    raise ValueError('relocation target is not supported .text')
                continue
            if s[1] != 4 or s[9] != RELA.size or s[5] % RELA.size:
                raise ValueError('expected ELF64 RELA')
            symbols = tables.get((oi, s[6]))
            if symbols is None:
                raise ValueError('relocation must link to SYMTAB')
            for off, info, addend in RELA.iter_unpack(e.section(si)):
                idx, kind = info >> 32, info & 0xffffffff
                if kind not in (2, 4) or idx >= len(symbols) or off+4 > e.sh[s[7]][5]:
                    raise ValueError('unsupported or out-of-range relocation')
                sym = symbols[idx]
                if sym[3] == 0:
                    if sym[0] not in globals_:
                        raise ValueError('undefined symbol: ' + sym[0])
                    target = globals_[sym[0]]
                elif sym[1] >> 4 == 1:
                    target = globals_[sym[0]]
                else:
                    target = address(oi, sym)
                pos = locations[oi, s[7]] + off
                value = target + addend - (BASE + TEXT + pos)
                if not -(1 << 31) <= value < (1 << 31):
                    raise ValueError('PC-relative relocation overflow')
                struct.pack_into('<i', image, pos, value)
    ident = b'\x7fELF\x02\x01\x01' + bytes(9)
    # Section headers are unnecessary for kernel execution. Add a nonexec stack PH.
    head = EH.pack(ident, 2, 62, 1, globals_['_start'], 64, 0, 0,
                   64, 56, 2, 0, 0, 0)
    load = PH.pack(1, 5, 0, BASE, BASE, TEXT+len(image), TEXT+len(image), 4096)
    stack = PH.pack(0x6474e551, 6, 0, 0, 0, 0, 0, 16)
    result = head + load + stack
    result += bytes(TEXT-len(result)) + image
    Path(output).write_bytes(result)
    os.chmod(output, 0o755)
    print(f'{output}: entry={globals_["_start"]:#x}, text={len(image)} bytes')

if __name__ == '__main__':
    try:
        if len(sys.argv) < 3:
            raise ValueError('usage: minild.py OUTPUT INPUT.o ...')
        link(sys.argv[2:], sys.argv[1])
    except (ValueError, OSError, IndexError, struct.error) as ex:
        sys.exit(f'link error: {ex}')
