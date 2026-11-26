#!/usr/bin/env python3
"""AFTAP host side: FPP1 source 6 images -> records.jsonl + records.bin.

    aftap_rx.py listen OUT_DIR [--deadline 60000] [--idle 3000] [--quiet 1000]
    aftap_rx.py af OUT_DIR [--deadline 8000] [--idle 3000]   one stock half-press AF (key S1ON inside the listen)
    aftap_rx.py parse STREAM.raw OUT_DIR          offline (a saved stream.raw)

The FPP1 framing (resync, torn images, seq gaps) is isp-lab's push_rx.Splitter;
LISTEN83 through fpshd is push_rx.listen -- this file adds only the AFTAP record
decoder.  An image holds `w` consecutive 4096-byte records (stride); each record
is checked on its own (magic, commit == seq, commit_not == ~seq).

Output: records.bin = every record that passed, as received (4096 B each);
records.jsonl = one line per record with every field except the three planes
(their CRC32 is listed; the bytes are in records.bin, `bin_index`);
images.jsonl = one line per FPP1 image.  `listen` sends no camera command
other than fpshd's own LISTEN83; `af` sends key S1ON (the trigger) and S1OFF twice.
Each record gets `stale` (mark_stale): committed before the listen started.
"""
import argparse, json, pathlib, struct, sys, zlib

HERE = pathlib.Path(__file__).resolve().parent
sys.path.insert(0, str(HERE.parents[1] / 'isp-lab' / 'host'))
import push_rx                                               # noqa: E402

SOURCE, FMT = 6, 7
RECORD_BYTES = 4096
REC_MAGIC = 0x31524641                                       # "AFR1"
N_AREA, MPOSM_WIN, LENS_WORDS = 51, 8, 6
# offsets: aftap.h (test_aftap checks this table against the header)
R = dict(MAGIC=0x000, SEQ=0x004, HITS_S=0x008, HITS_P=0x00C, T_S=0x010, T_P=0x014, COPY_US=0x018,
         FLAGS=0x01C, CALLER=0x020, MODEL=0x024, PARAM2=0x028, PARAM3=0x02C, SLOT_PTR=0x030,
         SLOT_KIND=0x03C, DROPS=0x048, REC_SKIP=0x04C, ROUTE=0x050, AFPOS=0x054, AGG=0x058, AGG_A8=0x068,
         AREA=0x06C, MPOSM_IDX=0x070, MPOSM=0x074, LENS=0x094, SLOT0=0x100, SLOT1=0x500, SLOT5=0x900,
         H=0xD00, L=0xDCC, COMMIT=0xFF8, COMMIT_NOT=0xFFC)
F = dict(SLOTS=1, PUBLISHED=2, SLOT0=4, SLOT1=8, SLOT5=16, UNPAIRED=32)
CALLERS = {0xC022C85C: 'AfContinuousObserver::v1'}          # the e9d0 return addresses we have named


def u32(b, o):
    return struct.unpack_from('<I', b, o)[0]


def words(b, o, n, fmt='I'):
    return list(struct.unpack_from(f'<{n}{fmt}', b, o))


def parse_record(b):
    """dict, or None when the record is not a committed AFTAP record."""
    if len(b) != RECORD_BYTES or u32(b, R['MAGIC']) != REC_MAGIC:
        return None
    seq = u32(b, R['SEQ'])
    if u32(b, R['COMMIT']) != seq or u32(b, R['COMMIT_NOT']) != (~seq & 0xFFFFFFFF):
        return None
    flags = u32(b, R['FLAGS'])
    kinds = words(b, R['SLOT_KIND'], 3)
    rec = {'seq': seq, 'hits_s': u32(b, R['HITS_S']), 'hits_p': u32(b, R['HITS_P']),
           't_s_us': u32(b, R['T_S']), 't_p_us': u32(b, R['T_P']), 'copy_us': u32(b, R['COPY_US']),
           'flags': flags, 'flag_names': [k for k, v in F.items() if flags & v],
           'caller': u32(b, R['CALLER']), 'caller_name': CALLERS.get(u32(b, R['CALLER'])),
           'model': u32(b, R['MODEL']), 'param2': u32(b, R['PARAM2']), 'param3': u32(b, R['PARAM3']),
           'slot_ptr': words(b, R['SLOT_PTR'], 3), 'slot_kind': kinds,
           'drops': u32(b, R['DROPS']), 'rec_skip': u32(b, R['REC_SKIP']),
           'route': u32(b, R['ROUTE']), 'afpos': u32(b, R['AFPOS']), 'agg': words(b, R['AGG'], 4),
           'agg_a8': u32(b, R['AGG_A8']), 'area': u32(b, R['AREA']), 'mposm_idx': u32(b, R['MPOSM_IDX']),
           'mposm_window': words(b, R['MPOSM'], MPOSM_WIN, 'i'), 'lens': words(b, R['LENS'], LENS_WORDS),
           'H': words(b, R['H'], N_AREA), 'L': words(b, R['L'], N_AREA)}
    planes = {}
    if flags & F['SLOTS']:
        for j, name in enumerate(('slot0', 'slot1', 'slot5')):
            if not flags & (F['SLOT0'] << j):
                planes[name] = None
                continue
            o = R[name.upper()]
            if name == 'slot5' and kinds[2] == 0:                # stock: slot 5 kind 0 = u16[256]
                planes[name] = words(b, o, 256, 'H')
            else:
                planes[name] = words(b, o, 256)
    rec['planes'] = planes
    return rec


def split_image(h, payload):
    """(records, rejected count) of one FPP1 image."""
    if h['source'] != SOURCE or h['fmt'] != FMT or h['stride'] != RECORD_BYTES or h['w'] * RECORD_BYTES != len(payload):
        return None, 0
    out, bad = [], 0
    for i in range(h['w']):
        b = payload[i * RECORD_BYTES:(i + 1) * RECORD_BYTES]
        r = parse_record(b)
        if r is None:
            bad += 1
        else:
            out.append((r, b))
    return out, bad


class Sink:
    """push_rx sink: decodes AFTAP images, keeps the rest as push_rx would."""

    def __init__(self, out):
        self.out = pathlib.Path(out)
        self.out.mkdir(parents=True, exist_ok=True)
        self.rec_bin = open(self.out / 'records.bin', 'ab')
        self.rec_js = open(self.out / 'records.jsonl', 'a')
        self.img_js = open(self.out / 'images.jsonl', 'a')
        self.other = push_rx.file_sink(self.out / 'other')
        self.n_rec = self.n_bad = self.n_images = self.n_other = 0
        self.seq_gaps = 0
        self.last_seq = None

    def __call__(self, h, payload):
        recs, bad = split_image(h, payload)
        if recs is None:
            self.n_other += 1
            return self.other(h, payload)
        self.n_images += 1
        self.n_bad += bad
        self.img_js.write(json.dumps(dict(h, records=len(recs), rejected=bad)) + '\n')
        for r, b in recs:
            if self.last_seq is not None and r['seq'] != self.last_seq + 1:
                self.seq_gaps += (r['seq'] - self.last_seq - 1) & 0xFFFFFFFF
            self.last_seq = r['seq']
            planes = r.pop('planes')
            r['planes_crc32'] = {k: (None if v is None else zlib.crc32(b[R[k.upper()]:R[k.upper()] + 0x400]))
                                 for k, v in planes.items()}
            r['bin_index'] = self.n_rec
            self.rec_bin.write(b)
            self.rec_js.write(json.dumps(r) + '\n')
            self.n_rec += 1

    def close(self):                                       # push_rx.listen closes it too: idempotent
        if getattr(self, '_closed', False):
            return
        self._closed = True
        for f in (self.rec_bin, self.rec_js, self.img_js):
            f.close()
        self.other.close()

    def stats(self):
        return {'aftap_images': self.n_images, 'records': self.n_rec, 'rejected_records': self.n_bad,
                'record_seq_gaps': self.seq_gaps, 'other_images': self.n_other}


# A camera that pushed while nobody listened holds its oldest records: one push in flight (<= 16) plus a full
# ring (32), then drops the newer ones.  So a listen starts with up to STALE_MAX old records and then a seq gap.
#   basis  2026-11-26 step 2 (validation/20261126-aftap-step2/LOG.md b_s1: 32 old records, then a 756 gap)
STALE_MAX = 16 + 32


def mark_stale(recs):
    """recs (in arrival order): set r['stale'] on those before the first seq gap, if that gap comes within
    STALE_MAX records -- they were committed before the listen started.  Returns how many."""
    for i in range(1, min(len(recs), STALE_MAX + 1)):
        if recs[i]['seq'] != (recs[i - 1]['seq'] + 1) & 0xFFFFFFFF:
            for r in recs[:i]:
                r['stale'] = True
            for r in recs[i:]:
                r['stale'] = False
            return i
    for r in recs:
        r['stale'] = False
    return 0


def finish(out, stats):
    """Rewrite records.jsonl with the stale marks; add the count to stats."""
    path = pathlib.Path(out) / 'records.jsonl'
    recs = [json.loads(l) for l in path.read_text().splitlines() if l.strip()] if path.exists() else []
    stats['stale_records'] = mark_stale(recs)
    path.write_text(''.join(json.dumps(r) + '\n' for r in recs))
    return stats


def parse_stream(data, out):
    sink = Sink(out)
    sp = push_rx.Splitter(sink)
    try:
        sp.feed(data)
    finally:
        sink.close()
    return {'fpp1': sp.stats(), 'aftap': finish(out, sink.stats())}


def listen(out, deadline_ms, idle_ms, quiet_ms, max_bytes=1 << 30, trigger=None):
    """push_rx.listen with this decoder as the sink (fpshd 3.3.0 LISTEN83; trigger = one shell line sent
    after the listen started, or None to send nothing)."""
    out = pathlib.Path(out)
    sink = Sink(out)
    saved = push_rx.file_sink
    push_rx.file_sink = lambda _out: sink
    try:
        end, reply, stats = push_rx.listen(out, max_bytes, idle_ms, deadline_ms, quiet_ms=quiet_ms, trigger=trigger)
    finally:
        push_rx.file_sink = saved
        sink.close()
    rep = {'end': end, 'reply': reply, 'fpp1': stats, 'aftap': finish(out, sink.stats())}
    (out / 'aftap.json').write_text(json.dumps(rep, indent=1, default=str))
    return rep


# One stock half-press AF, recorded from its first evaluation: the listen is running before S1 goes down
# (LISTEN83's trigger line), and ends on idle because a locked AF-S stops calling C023E9D0.
#   basis  2026-11-26 step 2 (validation/20261126-aftap-step2/LOG.md d_s1 / f2_s1held)
FPSH = HERE.parents[2] / 'fpSup' / 'fp_usb_shell' / 'host' / 'fpsh'


def af(out, deadline_ms=8000, idle_ms=3000, quiet_ms=1000):
    import subprocess, time
    try:
        rep = listen(out, deadline_ms, idle_ms, quiet_ms, trigger='key S1ON')
    finally:
        time.sleep(quiet_ms / 1000 + 0.2)                    # fpshd refuses commands during q=
        for _ in range(2):                                   # S1OFF twice: once seen lost (ui_drive.py)
            subprocess.run([str(FPSH), 'key', 'S1OFF'], capture_output=True, timeout=30)
            time.sleep(0.5)
    return rep


def main():
    ap = argparse.ArgumentParser(description=__doc__, formatter_class=argparse.RawDescriptionHelpFormatter)
    sub = ap.add_subparsers(dest='cmd', required=True)
    l = sub.add_parser('listen'); l.add_argument('out', type=pathlib.Path)
    l.add_argument('--deadline', type=int, default=60000)
    l.add_argument('--idle', type=int, default=3000)
    l.add_argument('--quiet', type=int, default=1000)
    f = sub.add_parser('af', help='listen, half-press (key S1ON) inside the listen, release after')
    f.add_argument('out', type=pathlib.Path)
    f.add_argument('--deadline', type=int, default=8000)
    f.add_argument('--idle', type=int, default=3000)
    p = sub.add_parser('parse'); p.add_argument('stream', type=pathlib.Path); p.add_argument('out', type=pathlib.Path)
    a = ap.parse_args()
    if a.cmd == 'parse':
        print(json.dumps(parse_stream(a.stream.read_bytes(), a.out)))
    elif a.cmd == 'af':
        print(json.dumps(af(a.out, a.deadline, a.idle), default=str))
    else:
        print(json.dumps(listen(a.out, a.deadline, a.idle, a.quiet), default=str))


if __name__ == '__main__':
    main()
