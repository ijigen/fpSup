"""UIC_WAY_PLAN T1: what the camera's OWN record interpreter (FUN_c05e6400, under unicorn via
research/ui/tools/nbu_probe) reads from each record, token by token.  Offline, read-only.

A token = (kind, offset in the record, width): kind 'b' signed byte (C05E5D78), 'w' BE u32 (C05E5DB8),
'f' float (C05E5E20, reads a word), 'blk' block copy (C05E5E38), 'skip' (C05E5EA8).  Widths come from the
cursor at ctx+4 between reads.  A record is 'covered' when its tokens tile 0..size with no gap or overlap:
then the firmware itself says which bytes are fields, and a codec that reproduces the token list re-encodes
the record exactly.
    python3 -B tools/uic_tokens.py PAGE [--tag 0x10003] [--n 3]"""
import pathlib
import sys

ROOT = pathlib.Path(__file__).resolve().parents[3]
sys.path.insert(0, str(ROOT / 'research/ui/tools/nbu_probe'))
import nbu_probe as NP  # noqa: E402

KIND = {NP.READ_BYTE: 'b', NP.READ_WORD: 'w', NP.READ_FLOAT: 'f', NP.READ_BYTES: 'blk', NP.SKIP: 'skip'}


class TokenProbe(NP.NbuProbe):
    BIG_HEAP, BIG_HEAP_SIZE = 0x30000000, 0x4000000   # the base probe's 1.4 MB heap is too small for the QS pages

    def __init__(self, image):
        super().__init__(image)
        self.reads = None
        self.uc.mem_map(self.BIG_HEAP, self.BIG_HEAP_SIZE, NP.UC_PROT_READ | NP.UC_PROT_WRITE)
        self.HEAP_END = self.BIG_HEAP + self.BIG_HEAP_SIZE
        self.cursor = self.BIG_HEAP

    def write(self, address, data):
        if self.BIG_HEAP <= address <= address + len(data) <= self.HEAP_END:
            self.uc.mem_write(address, bytes(data))
            return
        super().write(address, data)

    def _instruction(self, uc, address, size, _user):
        if self.reads is not None and address in KIND:
            ctx = uc.reg_read(NP.UC_ARM_REG_R0)
            self.reads.append((KIND[address], self.words(ctx + 4)[0]))
        return super()._instruction(uc, address, size, _user)


def tokens(reads, start, end):
    """[(kind, rel offset, width)]; nested reads at one cursor (float -> word) keep the outer kind."""
    out = []
    for kind, cur in reads:
        if out and out[-1][1] == cur - start:
            continue
        out.append([kind, cur - start, None])
    for i, t in enumerate(out):
        t[2] = (out[i + 1][1] if i + 1 < len(out) else end - start) - t[1]
    return [tuple(t) for t in out]


def walk(probe, name, limit=200000):
    """Yield (tag, offset, size, tokens) for every record of a resource set, as the firmware reads it."""
    probe.allow(*probe.OBJECT_FACTORY, 'object factory')
    probe.survey = True
    probe.open_set(name)
    for _ in range(limit):
        probe.reads = []
        tr = probe.record()
        reads, probe.reads = probe.reads, None
        yield tr.token, tr.cursor_in, tr.consumed, tokens(reads, tr.cursor_in, tr.cursor_out)
        if tr.result:
            return
    raise NP.ProbeError(f'{name}: no end within {limit} records')


def covered(size, toks):
    pos = 0
    for _k, off, w in toks:
        if off != pos or w <= 0:
            return False
        pos += w
    return pos == size


def main(argv):
    import argparse
    import time
    ap = argparse.ArgumentParser()
    ap.add_argument('page')
    ap.add_argument('--tag', type=lambda s: int(s, 0))
    ap.add_argument('--n', type=int, default=2)
    a = ap.parse_args(argv)
    probe = TokenProbe(NP.load_firmware(NP._default_image()))
    probe.install_arena()
    t0, shown, n, bad = time.time(), {}, 0, 0
    for tag, off, size, toks in walk(probe, a.page):
        n += 1
        ok = covered(size, toks)
        bad += not ok
        if (a.tag is None or tag == a.tag) and shown.get(tag, 0) < a.n:
            shown[tag] = shown.get(tag, 0) + 1
            print(f'{tag:#x} +{off:#x} size {size} covered={ok}: {toks[:40]}')
    print(f'{a.page}: {n} records, {bad} not covered, {time.time() - t0:.1f} s')


if __name__ == '__main__':
    main(sys.argv[1:])
