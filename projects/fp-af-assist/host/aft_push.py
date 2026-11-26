import sys, json, pathlib, struct
sys.path.insert(0, '/Users/dido/Developer.localized/SIGMAfp_re/fpSup/fp_usb_shell')
sys.path.insert(0, '/Users/dido/Developer.localized/SIGMAfp_re/projects/fp-af-assist/aftap')
import aftap_rx, push_rx
from putfile import put, mem_get
import os, re, json as _j
_BJ = _j.load(open('/Users/dido/Developer.localized/SIGMAfp_re/projects/fp-af-assist/aftap/dist/build.json'))
_LOG = open(os.environ['LOADLOG'], 'rb').read().decode('latin1')   # the CURRENT boot's LOAD.LOG
_BLK = int(re.search(r'0A ([0-9A-F]{8}) \w+ ' + re.escape(_BJ['file']), _LOG).group(1), 16)
LEVEL = _BLK + _BJ['state_at'] + _BJ['state']['level']
assert mem_get(_BLK + _BJ['state_at'], 1)[0] == 0x50544641, 'state magic not AFTP: wrong address'
print('block', hex(_BLK), 'level at', hex(LEVEL))
def setlevel(v):
    put(LEVEL, struct.pack('<I', v), 'level')
    print('level now', mem_get(LEVEL, 1))
def listen(out, ms, trigger=None):
    out = pathlib.Path(out); sink = aftap_rx.Sink(out)
    saved = push_rx.file_sink; push_rx.file_sink = lambda _o: sink
    try:
        end, reply, stats = push_rx.listen(out, 1 << 30, int(__import__("os").environ.get("IDLE","1500")), ms, quiet_ms=1000, trigger=trigger)
    finally:
        push_rx.file_sink = saved
    rep = {'end': end, 'reply': reply, 'fpp1': stats, 'aftap': sink.stats()}
    (out / 'aftap.json').write_text(json.dumps(rep, indent=1, default=str))
    print(json.dumps(rep, default=str)[:1500])
if __name__ == '__main__':
  cmd = sys.argv[1]
  if cmd == 'level': setlevel(int(sys.argv[2]))
  elif cmd == 'listen': listen(sys.argv[2], int(sys.argv[3]), sys.argv[4] if len(sys.argv) > 4 else None)
