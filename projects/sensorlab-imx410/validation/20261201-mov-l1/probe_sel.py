"""L1: read sq_test 17 (status, raw words) and 18 (the last ap_sel) -- callfn + mem get only, idle checked."""
import json, pathlib, sys
P = pathlib.Path('/Users/dido/Developer.localized/SIGMAfp_re/worktrees/qs-uic/projects/sensorlab-imx410')
sys.path.insert(0, str(P / 'tools/live')); sys.path.insert(0, '/Users/dido/Developer.localized/SIGMAfp_re/fpSup/fp_usb_shell')
import dc_probe as DP
D = pathlib.Path(sys.argv[1])
block, ver = DP.parse_load_log((D / 'LOAD-after.LOG').read_bytes().decode('latin1'), None)
b = json.loads((P / f'qs/out-live/build-{ver}.json').read_text())
assert b['sha256'].startswith('eb607e85'), b['sha256']
DP.idle()
cam = DP.Cam(block, b['sq_test_off'])
out = {'block': hex(block), 'ver': ver}
for n, cnt in ((17, 52), (18, 19)):
    a = cam.op(n)
    out[n] = cam.words(a, cnt)
print(json.dumps(out))
