"""Small, strict ELF64 reader shared by the inspector and the teaching linker."""
import struct
from pathlib import Path

EH = struct.Struct('<16sHHIQQQIHHHHHH')
SH = struct.Struct('<IIQQQQIIQQ')
PH = struct.Struct('<IIQQQQQQ')
SYM = struct.Struct('<IBBHQQ')
RELA = struct.Struct('<QQq')

class ELF:
    def __init__(self, path):
        self.data = Path(path).read_bytes()
        self.h = self.unpack(EH, 0)
        h = self.h
        if h[0][:7] != b'\x7fELF\x02\x01\x01' or h[2] != 62 or h[3] != 1 or h[8] != 64:
            raise ValueError('expected ELF64 little-endian x86-64 version 1')
        if h[10] == 65535 or h[13] == 65535 or (h[6] and not h[12]):
            raise ValueError('extended ELF numbering is unsupported')
        if h[10] and h[9] != PH.size or h[12] and h[11] != SH.size:
            raise ValueError('unexpected table entry size')
        self.ph = [self.unpack(PH, h[5] + i*PH.size) for i in range(h[10])]
        self.sh = [self.unpack(SH, h[6] + i*SH.size) for i in range(h[12])]
        for s in self.sh:
            if s[1] != 8:
                self.slice(s[4], s[5])
        if self.sh and not 0 < h[13] < len(self.sh):
            raise ValueError('missing section name table')
        names = self.section(h[13]) if self.sh else b''
        self.names = [self.string(names, s[0]) for s in self.sh]

    def slice(self, off, size):
        if off < 0 or size < 0 or off > len(self.data) or size > len(self.data)-off:
            raise ValueError('file range out of bounds')
        return self.data[off:off+size]

    def unpack(self, fmt, off):
        return fmt.unpack(self.slice(off, fmt.size))

    def section(self, i):
        if not 0 <= i < len(self.sh) or self.sh[i][1] == 8:
            raise ValueError('invalid file-backed section')
        s = self.sh[i]
        return self.slice(s[4], s[5])

    @staticmethod
    def string(table, off):
        if not 0 <= off < len(table):
            raise ValueError('string offset out of bounds')
        end = table.find(b'\0', off)
        if end < 0:
            raise ValueError('unterminated string')
        return table[off:end].decode('ascii')

    def symbols(self, i):
        s = self.sh[i]
        if s[1] != 2 or s[9] != SYM.size or s[5] % SYM.size:
            raise ValueError('expected SYMTAB with 24-byte entries')
        if not 0 <= s[6] < len(self.sh) or self.sh[s[6]][1] != 3:
            raise ValueError('invalid symbol string table')
        strings = self.section(s[6])
        return [(self.string(strings, row[0]), *row[1:])
                for row in SYM.iter_unpack(self.section(i))]

if __name__ == '__main__':
    import sys
    try:
        e = ELF(sys.argv[1])
        print(f'type={e.h[1]} machine={e.h[2]} entry={e.h[4]:#x}')
        for p in e.ph:
            print(f'PH type={p[0]} flags={p[1]:#x} off={p[2]:#x} '
                  f'vaddr={p[3]:#x} filesz={p[5]:#x} memsz={p[6]:#x}')
        for i, s in enumerate(e.sh):
            print(f'SH {i} {e.names[i]} type={s[1]} off={s[4]:#x} size={s[5]:#x}')
    except (ValueError, OSError, IndexError, struct.error) as ex:
        sys.exit(f'ELF error: {ex}')
