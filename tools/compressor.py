#!/usr/bin/env python3
"""Compress and uncompress the result logs that are too large for the repository.

Two Tamarin logs of the SAPIC+ corpus are larger than GitHub accepts (100 MB per file): Tamarin prints the
whole proof of each lemma. The repository holds them as `.txt.xz`; run this script to get the `.txt` back.

    python3 tools/compressor.py decompress    # writes each .txt next to its .txt.xz and checks it
    python3 tools/compressor.py compress      # writes each .txt.xz, checks it, removes the .txt
    python3 tools/compressor.py status        # which form of each file is present
"""
import hashlib
import lzma
import os
import sys

ROOT = os.path.dirname(os.path.dirname(os.path.abspath(__file__)))

# path of the original log: (SHA-256, size in bytes, modification time)
FILES = {
    'results/SAPIC/ssh-with-one-forwarding/tamarin-prover/HeadTail/AllLemmas.txt':
        ('a3427e39b5291fea9c595f35b84a1766f575bbb972d107f5b9ed9ff3542170c4', 912611137, 1794976526),
    'results/SAPIC/ssh-with-one-forwarding/tamarin-prover/VariadicSymbol/AllLemmas.txt':
        ('35fb079aadb13e5abea0572ebebbb0ee977d6c362d567655afd105973d098717', 634688201, 1794977202),
}

CHUNK = 1 << 24


def digest(stream):
    h, n = hashlib.sha256(), 0
    while chunk := stream.read(CHUNK):
        h.update(chunk)
        n += len(chunk)
    return h.hexdigest(), n


def compress(rel, sha, size, mtime):
    txt = os.path.join(ROOT, rel)
    xz = txt + '.xz'
    if not os.path.exists(txt):
        return 'already compressed' if os.path.exists(xz) else 'MISSING (neither .txt nor .txt.xz)'
    with open(txt, 'rb') as f:
        if digest(f) != (sha, size):
            return 'NOT COMPRESSED: the .txt is not the recorded original'
    tmp = xz + '.tmp'
    with open(txt, 'rb') as src, lzma.open(tmp, 'wb', preset=9 | lzma.PRESET_EXTREME) as dst:
        while chunk := src.read(CHUNK):
            dst.write(chunk)
    try:
        with lzma.open(tmp, 'rb') as f:
            ok = digest(f) == (sha, size)
    except (lzma.LZMAError, EOFError):
        ok = False
    if not ok:
        os.remove(tmp)
        return 'NOT COMPRESSED: the archive does not decompress to the original'
    os.replace(tmp, xz)
    os.utime(xz, (mtime, mtime))
    os.remove(txt)
    return f'compressed, {size} -> {os.path.getsize(xz)} bytes'


def decompress(rel, sha, size, mtime):
    txt = os.path.join(ROOT, rel)
    xz = txt + '.xz'
    if not os.path.exists(xz):
        return 'already decompressed' if os.path.exists(txt) else 'MISSING (neither .txt nor .txt.xz)'
    tmp = txt + '.tmp'
    h, n = hashlib.sha256(), 0
    try:
        with lzma.open(xz, 'rb') as src, open(tmp, 'wb') as dst:
            while chunk := src.read(CHUNK):
                h.update(chunk)
                n += len(chunk)
                dst.write(chunk)
        ok = (h.hexdigest(), n) == (sha, size)
    except (lzma.LZMAError, EOFError):
        ok = False
    if not ok:
        os.remove(tmp)
        return 'NOT DECOMPRESSED: the archive is damaged or does not match the recorded original'
    os.replace(tmp, txt)
    os.utime(txt, (mtime, mtime))
    return f'decompressed, {size} bytes (the .txt.xz is kept)'


def status(rel, sha, size, mtime):
    txt = os.path.join(ROOT, rel)
    have = [x for x, p in (('.txt', txt), ('.txt.xz', txt + '.xz')) if os.path.exists(p)]
    return ' and '.join(have) + ' present' if have else 'MISSING'


def main():
    actions = {'compress': compress, 'decompress': decompress, 'status': status}
    if len(sys.argv) != 2 or sys.argv[1] not in actions:
        sys.exit(f'usage: {sys.argv[0]} compress|decompress|status')
    failed = False
    for rel, (sha, size, mtime) in FILES.items():
        result = actions[sys.argv[1]](rel, sha, size, mtime)
        failed |= result.startswith(('NOT', 'MISSING'))
        print(f'{rel}: {result}', flush=True)
    sys.exit(1 if failed else 0)


if __name__ == '__main__':
    main()
