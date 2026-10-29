"""Exercise the supported contract and important rejection paths on Linux x86-64."""
import struct
import subprocess
import sys
from pathlib import Path
from elf64 import ELF, RELA

B = Path('build')
def run(args, code=0, contains=None):
    p = subprocess.run([str(a) for a in args], text=True, capture_output=True, timeout=10)
    assert p.returncode == code, (args, p.returncode, p.stdout, p.stderr)
    if contains:
        assert contains in p.stdout + p.stderr, (args, p.stdout, p.stderr)
    print('PASS', ' '.join(str(a) for a in args))

run([B/'hello'], contains='hello ELF: 14 0')
run([B/'tiny'], 42)
run([B/'gnu-tiny'], 42)
run([sys.executable, 'minild.py', B/'tiny-reversed', B/'answer.o', B/'start.o'])
run([B/'tiny-reversed'], 42)
run([B/'loader', B/'payload.elf'], 42, 'payload returned 42')
run([B/'loader', B/'hello'], 1, 'expected small')
run([B/'loader', B/'hello-nopie'], 1, 'unsupported program header')
run([sys.executable, 'elf64.py', B/'tiny'], contains='entry=0x40001000')
run([sys.executable, 'minild.py', B/'bad', B/'start.o'], 1, 'undefined symbol')
run([sys.executable, 'minild.py', B/'bad', B/'start.o', B/'answer.o', B/'answer.o'], 1, 'duplicate symbol')
run([sys.executable, 'minild.py', B/'bad', B/'payload.o'], 1, 'only nonempty allocatable')

def damaged(name, source, offset, fmt, value):
    data = bytearray(Path(source).read_bytes())
    struct.pack_into(fmt, data, offset, value)
    p = B/name
    p.write_bytes(data)
    return p

p = B/'truncated'
p.write_bytes(b'\x7fELF')
run([B/'loader', p], 1, 'invalid file size')
run([sys.executable, 'elf64.py', p], 1, 'out of bounds')
e = ELF(B/'payload.elf')
ph = e.h[5]
p = damaged('bad-filesz', B/'payload.elf', ph+32, '<Q', 1 << 63)
run([B/'loader', p], 1, 'invalid segment')
p = damaged('bad-entry', B/'payload.elf', 24, '<Q', 0)
run([B/'loader', p], 1, 'entry is not')
p = damaged('bad-wx', B/'payload.elf', ph+4, '<I', 7)
run([B/'loader', p], 1, 'invalid segment')
p = damaged('bad-overlap', B/'payload.elf', ph+56+16, '<Q', e.ph[0][3])
run([B/'loader', p], 1, 'overlapping')
e = ELF(B/'start.o')
si = next(i for i, s in enumerate(e.sh) if s[1] == 4)
s = e.sh[si]
info = e.unpack(RELA, s[4])[1]
p = damaged('bad-reloc.o', B/'start.o', s[4]+8, '<Q', (info & ~0xffffffff) | 1)
run([sys.executable, 'minild.py', B/'bad', p, B/'answer.o'], 1, 'unsupported or out-of-range')
p = damaged('bad-offset.o', B/'start.o', s[4], '<Q', 1 << 63)
run([sys.executable, 'minild.py', B/'bad', p, B/'answer.o'], 1, 'unsupported or out-of-range')
# GNU ld and our linker must patch the same instruction bytes for this fixture.
ours, gnu = ELF(B/'tiny'), ELF(B/'gnu-tiny')
text = gnu.section(gnu.names.index('.text'))
assert ours.slice(4096, len(text)) == text
print('PASS text bytes agree with GNU ld')
print('All checks passed')
