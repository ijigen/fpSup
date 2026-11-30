# MOV design: Sensor Lab readout for MOV (H.264) recording (2026-11-30, offline research, no product code)

Bei 11-30: 「直接做 B」. This note turns `MOV_FEASIBILITY.md` §4 steps 1–2 into an implementation design.
Evidence: `tools/mov_research.py` → `validation/20261130-mov-research/` (README there).
**[驗]** = shown by that tool (unicorn on `out/MAIN_c0000000.bin`, the real apply unit) or read in the decomp.
**[推]** = inferred. **[機]** = an earlier camera record. Nothing here ran on the camera.
§10 (what CDNG can do that MOV can or cannot) uses `tools/mov_encoder_research.py` → `validation/20261130-mov-encoder/`.

## 0. The design in short

- Same virtual sensor mode as CDNG (the slot's `id`, its standby on profile 5). MOV adds only a third virtual pid per
  slot (`mpid`) and a MOV canvas.
- Two new hooks:
  - **H_MOV** at `C043BB00`, the `bl FUN_c043cdb8` for the general MOV table. It returns our RAM entry
    `{3, mpid, id, stock key}`.
  - **H_V5GEN** at `C043C290`, v5's "is the entry in the general table" call. It answers 1 for our entry.
- The MOV canvas = the stock MOV row of the same key (for example UHD30 → pid 101) plus 12 formula words:
  window `F4/F8`, scale `FC/100`, zoom `60/D0`, raster `0C/10`, cut `D8/E0`, visible `20/28`.
  The output class `44`, record class `F0`, planes `80/84`, rate `30`, `A4` and the rest stay stock.
- Gates at commit:
  - 16:9 at an isotropic bin (1×1, 2×2, 3×3) and 12-bit AD;
  - the stock MOV geometry envelope;
  - LV bytes ≤ the stock row of the same key;
  - sensor rate at or above the carrier (+0..+491 ppm, VMAX rounded **down**);
  - the existing standby gate;
  - EIS off.
- No pid-class hook: class 0 reaches the same value as the MOV class at the class bit's only reader [驗 decomp].

## 1. What the firmware does (the facts the design rests on)

| Fact | Tag |
|---|---|
| CINE + MOV REC: `XC_LiveViewConfiguratorW71c1::v3` (cfg kind 2, `cfg[0x24]` = 0) → `FUN_c043b988`. With `cfg[0x25]`, `[0x26]` and `[0x45]` all 0 it runs `bl FUN_c043cdb8(obj, 0xC0BE4D50, key)` at **C043BB00**. Word `EB0004AC`; nobody in `ap.c` claims it. hdmi-raw-lab uses C043BAB0 and C043A1A0, not this. | 驗 |
| Other MOV routes from the same function: cfg45 table (C043BADC), HdmiRec (C043BA90), cfg25 (C043BA54). They are reached instead of C043BB00 when those flags are set. | 驗 decomp |
| MOV standby is a different route. The standby picker `C043CCF8` on `0xC0BE4990` "MOV*" gives pid 5 / mode 8, a 3×3 2016×1344 read. So stock MOV switches the readout at REC start (mode 8 → 7 for UHD30). Sensor Lab's H_PICK already gives our `sentry` there. | 驗 table / 推 timing |
| The key is built as UHD\|FHD + rate (+EIS, +CROP). FUN_c043d368 passes 3840×2160 for "UHD" keys, else 1920×1080, into each LV mode — **only for the boot-time LV budget**. 2026-11-30 correction (§10.1): the encoder size comes from the movie-size setting (user setting +0/+4), which also builds the key. | 驗 decomp |
| **v5 classifies the entry by its ROM address.** General ROM entry → display block +0x3F4 (UHD), +0x340 (FHD), +0x388 (FHD100/120). A RAM clone → default +0x268, and error 0x511 is logged. The RAM clone + an adapter at C043C290 → the stock block. | 驗 emulation |
| The ctor stores, per entry kind (entry +0), the max LV bytes (FUN_c0435588) over the ROM tables. Kind 3 (general + HdmiRec) max = 79 100 656 B (UHD EIS CROP). UHD30 = 54.7 MB, FHD30 = 30.0 MB, FHD120 = 13.8 MB. | 驗 emulation; what allocates from it: 推 |
| Gather: `FUN_c0439d18` reads 65 column tables by `mapping[pid]`. H_VPRO / H_CANVAS already sit on it. | 驗 (OG R1) |
| Pid class `FUN_c043a1c8` → holder +0x168. 101/115 → 4, 171 → 8, 74..79 / 130 / 199 / 361 → 0. Bit 4's only reader: FUN_c0436058 ← FUN_c03a6db8 ← FUN_c039dde8, which then calls `FUN_c030c980(ctrl, 3)`. With neither bit 4 nor bit 8 (gs = 0) it also calls 3. | 驗 |
| Free mapping ids: 74..80, 87..90, 115, 130, 199, 200 … 115 is the only free id inside a MOV range. Sensor Lab uses 74..77. | 驗 |
| Consumers: canvas → `FUN_c0434ef8` → MovSigProcess cfg (FUN_c0429910) → `FUN_c01d1630` copies it to the ISP state at 0xC31DF564. `+44` → state +0x0C (FUN_c01d3b78: register byte; FUN_c01cf388 does a RAW-side setup only when `+44` = 0). `+F0` → +0x5C (FUN_c01d3c10: 2 / 4 round sizes to even, 1 picks another path). `+80` → +0x08 (bit 16 = playback mode 3). `+84` → +0x104 (11 is special). `+A4` → +0x88 (a 20-way mode switch). | 驗 decomp; the meanings: 推 |

## 2. The stock MOV canvas rules [驗 on 144 stock profiles, all hold]

- M1 `F4/F8` = the mode's META W×H. M2 `FC/100` = META hbin/vbin as a float.
- M3 `60 = D0` (isotropic). `64/D4` = 1023 (no RWZM). `58/C4/5C/C8` = 0.
- M4, two patterns:
  - **scaled**: `raster = (ceil8(W·1024/z), round(H·1024/z))` and `D8/E0` = 0;
  - **cut**: zoom 1023, `raster ≤ floor(source)` and `D8/E0` = raster.
- M5 `visible + (16, 10) ≤ raster`. M6 visible is 16:9. M7 the encoder scales visible → output by 0.64..1.25.
- M8 `44` = 2 if the output pixel rate is above 150 Mpx/s (UHD, FHD100/120), else 1.
- M9 no RAW record: `00/04/24/2C/DC/E4` = 0, `80/84` = 9/10. M10 `F0` = 4.
- M11 `30` = the mode's nominal rate. M12 `A4` = 15 at ≥ 100 fps. M13 the modes are 12-bit.
- Envelope: window ≤ 6064×3412, zoom 1023..1600, source ≤ 6064×3412, raster ≤ 4816×2710, visible ≤ 3840×2160.
- The proposed formula (§4), fed each stock window, gives back 19 of the 26 non-EIS general rows word for word.
  The 7 rows it does not give are FHD ≤ 60 full, a third pattern: unity zoom, visible 3000×1687, encoder ×0.64.
  We do not need that pattern. FHD at zoom 1600 with `44` = 1 and visible 1920×1080 exists in stock (cfg45 pid 301).
- The CDNG preview rules R6 / R12 (source ≤ 2100 wide, ≤ 1710 rows) do **not** describe the MOV pipe. Stock MOV runs
  sources up to 6064×3412. They still apply to our standby canvas (the CDNG standby path).

## 3. Hooks

| Hook | Site / stock word | Kind | What it does |
|---|---|---|---|
| **H_MOV** (new) | `C043BB00` / `EB0004AC` | K_BL | Calls down. If a slot is live and has MOV on, the stock entry `e` is inside 0xC0BE4D50..+0x300, its key has no EIS, and its rate suffix = the slot's carrier: it fills `s->mentry = {3, s->mpid, s->id, e[3]}`, sets `s->mbase = mapping[e[1]]`, `A->picked = MOV`, `pick_bits = 0`, and returns `&s->mentry`. Otherwise it returns `e`. **The answer never depends on busy()** (the v0.7.1 lesson). |
| **H_V5GEN** (new) | `C043C290` / `EB0003C0` | K_BL | Calls down `FUN_c043d198(obj, entry, table)`. If r1 is a slot's `&mentry`, it returns 1. Then v5 runs its own key tests (UHD / FHD120 / FHD100, `cfg+0x16`) on our key pointer, which is the stock key. |
| H_VPRO (extend) | C043A18C | — | `mpid` → `s->mbase` (the stock row of the key that was asked). |
| H_CANVAS (extend) | C043A19C | — | `mpid` → write only the 12 MOV words (`s->mov[]`, `s->mmask`). No plane override, no `sclamp`, no `+0x30` (the stock row's `30` = the carrier's nominal). |
| H_GS (extend) | C03A6DD8 | — | `mpid` → return 0 (stock gs → class 0 → not raw movie). |
| H_PICK | C043CCF8 | — | No change. MOV standby "MOV*" → `sentry` (already). |
| Mode lookups, ac38, acd8, zg, v32, defc … | — | — | No change: the readout is the same virtual mode. |
| CDNG-only hooks (recrate, blk, blv, binpath, ffarm / fffix / ffdone, resync, pb*) | — | — | They must stay idle for a MOV pick. `ap_rec_picked()` must be false for `picked == MOV`, and `binfilt` = 0 in MOV. To check per hook. |

- No class hook. C043A1A0 is hdmi-raw-lab's site anyway.
- `mpid` = 78 / 79 (res-custom's pool; Sensor Lab ⟂ RES-Custom). One per slot, for the rotation.
  115 would be native MOV class, but it is only one id [推: not needed].
- Claims: +2 sites, +2 veneers.

## 4. The MOV formula (`core_mov_plan`, new in core/, host-tested)

Inputs: the virtual mode's window W×H and bin sx = sy, the output (UHD / FHD from the key), and the pattern.
- visible = the output size (3840×2160 or 1920×1080).
- **scaled**: z = the smallest z > 1024 with `ceil8(W·1024/z) ≤ R_w` and `round(H·1024/z) ≤ R_h`.
  R = 3888×2184 (UHD) or 1944×1093 (FHD), the stock rasters. Then raster = that, `D8/E0` = 0.
- **cut** (only when W×H ≥ visible + (16, 10) and the user wants a 1:1 centre): z = 1023, raster = visible + (16, 10),
  `D8/E0` = raster.
- Writes `0C 10 20 28 D8 E0 60 D0 F4 F8 FC 100`. Everything else = the base row (the stock pid of the key).
- Regression: it must give back the 19 stock rows (`formula_reproduces_stock`). The two mutants in the README prove
  that check can fail.

Commit gates (refuse = all stock, `AP_E_MOV`):
1. W·sx : H·sy is 16:9 within 0.5 %. sx = sy ∈ {1, 2, 3}. AD 12.
2. Inside the stock envelope (§2): zoom ≤ 1600, raster ≤ 4816×2710, source ≤ 6064×3412, window ≤ 6064×3412.
3. LV bytes (FUN_c0435588 on our canvas, with the key's size) ≤ the stock row of the same key.
   This is stricter than the kind-3 max. In v1 it is computed offline per recipe × key and kept as a table.
   The camera code does not run the formula for this. [驗 offline:
   - UHD scaled: 54 693 344..54 710 616 B, against pid 101's 54 710 616;
   - FHD scaled on the base pid 113 (FHD120): 13 795 384, equal to stock;
   - FHD scaled on the base 105 / 109: 13 865 764, against stock 29 978 968.]
   That this sum is what limits the buffers is 推.
4. Rate: VMAX = floor(CLK / (HMAX · carrier)) ≥ the readout's VMAX min, and the error is 0..+491 ppm (the stock range).
   Today's CDNG rounding (up) gives −7..−135 ppm for C1. It must not be used for MOV.
5. The existing standby gate (`apc_route_ok`): MOV standby shows our readout on profile 5.
6. EIS off. The stock CROP setting: see §8, question 3.

## 5. Which recipes MOV allows (v1) [驗 = mov_research candidates]

| Case | Readout | MOV | z | Carriers | RS (stock) |
|---|---|---|---|---|---|
| C1b | 6048×3402 1×1, 12 | UHD scaled | 1595 | 23.98–29.97 | 21.0 ms (21.1) |
| C1 | 6048×3402 1×1, 12fastW | UHD scaled | 1595 | 23.98–29.97 | 19.8 ms |
| C3b | 4032×2268 crop, 12fast | UHD scaled | 1064 | 23.98–29.97 | 10.4 ms |
| C2 / C2f | 2016×1134 3×3 / 3×3fast | FHD scaled | 1062 | ≤ 59.94 / ≤ 119.88 | 7.0 / 5.2 ms (FHD120: 7.8) |
| C2b | 3024×1702 2×2fast | FHD scaled | 1594 | ≤ 119.88 | 7.8 ms |

- Not in v1:
  - 14-bit AD (C3 breaks no rule, but no stock video mode is 14-bit; it needs its own live step);
  - UHD at 14-bit full width (X1: tops out at 22.48 fps);
  - a DC smaller than visible + (16, 10) (X2);
  - anisotropic bins (X4);
  - zoom > 1600 (X3, FHD from 1×1 at z 3186; the standby MOVAF30 runs 3072 on the same field, but no MOV row does);
  - CRCT bin (hbin / vbin 3: a RAW-record feature, `5C/C8` = 0 in MOV);
  - RES, DefaultCrop / Scale, anamorphic;
  - rates above the stock MOV maxima;
  - EIS.
- Gain, colour and NR stay the stock row's. A binned or faster readout changes noise and level; nobody has checked the
  look [推].

## 6. Freeze risks and how each is blocked before going live

| # | Risk | Block | Proof before live |
|---|---|---|---|
| F1 | A RAM entry gets display block +0x268 (no MOV outputs) → REC with a wrong pipe | H_V5GEN | unit test: v5 on `&mentry` gives 0x3F4 / 0x340 / 0x388, like the ROM entry of the same key (the `display_param` harness) |
| F2 | LV buffers sized at boot per kind; a larger canvas overflows | gate 3 (≤ the stock row of the same key) | unit test per allowed recipe × key |
| F3 | Readout switch at REC outside a commit (the v0.7.1 freeze) | MOV standby and MOV record use the **same** virtual mode. A slot whose standby is refused is refused for MOV too. | test: the REC-start sequence (H_PICK standby, then H_MOV) gives the same mode id; busy() flips nothing |
| F3b | HDMI / cfg45 / cfg25 routes skip C043BB00 → REC goes stock while the standby is ours = a switch ours → stock | **open**. v1: if H_MOV did not run at a REC start that had a MOV slot live, count it and leave the slot alone (no retry). Live step L6 decides. Better: find the HDMI / cfg45 state getter and refuse the commit. | — |
| F4 | Sensor slower than the carrier → encoder starvation or drift [推] | gate 4 (floor, 0..+491 ppm) | unit test on every carrier |
| F5 | Geometry outside what stock ever ran | gates 1–2 | unit test + the candidate table |
| F6 | CDNG-only hooks acting on a MOV pick (plane override 8/10, recrate, blk, binfilt, ffarm / resync, defc) | `picked == MOV` ≠ `ap_rec_picked`; `pick_bits = 0` | test: a MOV REC start makes no CDNG-hook write (event trace, a twin against stock) |
| F7 | `v3`'s re-find by pid (`FUN_c043c800(obj, *obj, 0)`) cannot find a virtual pid → default entry 0xC0BE4870 + log 0x480 [推] | the same is true for today's CDNG virtual pids. When `*obj` ≥ 1 is unknown. | not testable offline; watch the log at L3 |
| F8 | EIS key → our standby, but the MOV key has EIS | commit refuses EIS on; H_MOV refuses EIS keys | unit test |
| F9 | 14-bit AD into the MOV pipe | not offered in v1 | — |
| F10 | Our MOV clips in playback | they are plain UHD / FHD H.264 → stock playback [推]; the PB guard keys on CDNG tags | L3: play one clip only after Bei agrees (playback is a no-USB state) |

## 7. Live test plan (in order; each step only after the one before is clean)

Rules for every step: broadcast that the camera is in use; no USB during REC or playback; wait 12 s after a stop;
`fpsh ping` decides if the shell is alive; on a freeze, stop and report.

- **L0** Stock, read-only. Run in stock MOV standby; read `AP_LV_MGR+8` → pid and `IMAGER+4` → mode.
  Expect 5 / 8. After one stock MOV take (+12 s): the same again, and the take's pid if it can be read after the stop.
- **L1** MOV standby only, our readout. Test build: commit accepted in MOV for C1b. No H_MOV, no H_V5GEN, no REC.
  Look at: ping loop, LV picture and FOV, sq_test.
- **L2** Hooks armed, answering stock. H_MOV and H_V5GEN installed but H_MOV always returns the stock entry.
  Sensor Lab slot off (all stock). One short stock MOV take. Then: ping, the counters (H_MOV ran once per REC start),
  the clip is normal. This proves the veneers, not the canvas.
- **L3** First real MOV take: C1b UHD29.97 (the smallest delta from stock: window 6048×3402, zoom 1595, the rest as
  pid 101). Use `rec_take.sh`, 10 s. Check: ping; the clip is 3840×2160; frame count = duration × 29.97;
  no repeated or dropped frames (ffprobe pts); FOV against a stock UHD take; the log for 0x511 / 0x480.
- **L4** C1 (12fastW), C3b (S35 UHD), C2 (FHD 3×3) at their default carriers. One take each.
- **L5** Every carrier of one UHD case and one FHD case, including FHD 119.88 (C2f; base pid 113, `44` = 2,
  `A4` = 15).
- **L6** Edges: HDMI connected (F3b), EIS on (must refuse), the stock CROP key, boot straight into MOV, STILL ↔ CINE,
  the menu during standby.
- **L7** 30 takes of the default case (stability, not a single sample).

## 8. Questions for Bei (behaviour changes need his yes)

1. FORMAT: allow MOV while a Sensor Lab recipe is selected (today: AP_E_FORMAT → stock). What does the QS show in
   MOV: the recipe tiles only, with RES and FPS from the stock menu?
2. In MOV, the RES and FPS lists come from stock (UHD / FHD, stock carriers). Is a Sensor Lab RES / FPS selection
   ignored, or refused?
3. The stock CROP switch in MOV (key UHD30CROP): keep it independent (our geometry wins, the base row is the CROP row),
   or grey it out while Sensor Lab is on?
4. EIS: refuse the commit (stock), or turn EIS off?
5. Which first case: C1b (closest to stock), or C3b / C2 (a real benefit: rolling shutter about ½)?

## 9. Implementation order

1. `core_mov_plan` + host tests: the 19 stock rows, the candidates, the gates.
2. `ap.c`: `mpid`, `mentry`, `mbase`, `mov[]`; H_MOV, H_V5GEN; the H_VPRO / H_CANVAS / H_GS branches; the commit
   gates. Tests in `test_apply`: the route answer, the v5 offset through the real v5, LV bytes, the rate floor,
   H_GS 0, CDNG hooks idle, busy() independence, + mutants for each new branch.
3. UI (after §8).
4. Live L0..L7.

## 10. CDNG 能做、MOV 能不能做（逐項）

Bei 11-30: "whatever CDNG can do, MOV should do too". The v1 limits above (§5 "Not in v1") were copied from stock.
Evidence for this section: `tools/mov_encoder_research.py` → `validation/20261130-mov-encoder/` (README there).
In the table, **ASSERT** = the firmware's assert `C0011100`, which spins forever on the camera (a freeze).

### 10.1 What holds the stock limits in place

1. **The size comes from the movie-size setting, not from the LV key** [驗].
   - SetMovRecSize 2 / 3 → table `C0742228` (only 1920×1080 and 3840×2160) → user setting `+0/+4`.
   - The same W×H feeds two places:
     - the LV key `C0437B48`: DCI4K / UHD / HD, else **FHD**;
     - the MovClass params `C0389CA8` → encoder / muxer.
   - So a new size needs both:
     - a W×H in the setting, by hook or by writing the setting;
     - the LV side made to produce that output. H_MOV must not trust a key that says "FHD" for 6K.
2. **The quality table `C0B9BA08` is in every take** (`C0388680`) [驗]:
   - a stock W with a new H → **ASSERT**;
   - an unknown W or rate → row 6 (FHD 59.94) with a wrong `rate2` and bitrate.
   - A new size or rate needs a hook on `C0388680`'s caller in `C0389CA8` (or on its return) that supplies our own row.
3. **The rate is one of 11 SDK enums** [驗]:
   - app enum 5 or ≥ 12 → **ASSERT** (`C06B1780`);
   - timescale (`C0720C78`) and delta 1000 / 1001 (`C071E700`) come from the same enum.
   - A rate outside the 11 needs the muxer helpers hooked (`C0720C78`, `C071E700`, `C071E728`) and a codec rate
     value (`C0725A38`). The container itself takes any timescale.
4. **Encoder load: no check in code, but every stock row is ≤ 0.98 M MB/s.** That is about level 5.1's MaxMBPS
   [驗 numbers; that it is the hardware's limit: 推].
   - The level code tops out at 5.2. There is no level 6.
   - Frames ≥ about 3840×1920 are labelled 5.1 or 5.2 whatever their size.
5. **The LV buffers are sized at boot** (kind-3 max 79.1 MB) [驗]. 6K output needs 133.6 MB.
6. **The encoder work area is one run-time pool allocation** (`C03892D8`, pool 7). `C06B0AE0` asserts if the size
   computed in `C070EED0` is larger. Its size is unknown offline.

### 10.2 The table

> Bei 11-30：負載倍數（"1.6–2.5× the stock maximum"）只是和原廠最大值比，**不是測過的上限**。Sensor Lab 在 CDNG 也超過原廠負載還是做出來了。表裡凡是「負載」理由的一律當**未測、要上機試**，不當「不行」。只有「原廠程式不加 hook 會 ASSERT／凍結」是 [驗] 的硬限制，而它們都能用 hook 繞過。

| CDNG capability | MOV possible? | Evidence | Hook / work | Risk |
|---|---|---|---|---|
| **DC crop** (any window, 1:1 or scaled) | **Yes**, at UHD / FHD output, inside the stock geometry envelope (§2). | Stock CROP is itself only a cropped mode + cut geometry. 13 CROP rows: only the geometry words differ [驗]. | §4 formula (cut / scaled). DC smaller than visible + (16, 10) needs an upscale (zoom < 1023 never seen in MOV). | Low–medium. Upscale is untried. |
| **RES = UHD / FHD** | **Yes** | stock | none (v1) | — |
| **RES = DCI 4096×2160** | **Probably** [推], at ≤ 25 fps (0.85–0.88× stock load); 29.97 is 1.06×. | The DCI4K key exists (HDMI RAW table only). Quality lookup falls back. LV 57.9 MB ≤ 79.1. Work 1.02× UHD [驗]. | Size into the setting; own quality row (hook `C0388680`); a DCI LV row / H_MOV base; LV output size 4096×2160. | Medium. Is the 4096 line width OK in the YUV pipe and the encoder? [推 yes: HDMI out runs 4096] |
| **RES = 2.39 / 3:2 / other with W = 3840 or 1920** | Possible after a hook. **Stock code freezes.** | `C0388680` ASSERT for 3840×1608, 3840×2560, 1920×800 [驗]. Load ≤ 1.0× at 29.97. LV 41.0 MB (2.39). | The quality-row hook is mandatory **before** any non-16:9 height reaches MovClass. LV visible / raster formula with a non-16:9 visible. | **High if the hook is missing** (freeze at REC start). |
| **RES = 6K (6048×3402)** | **Untested — needs a live try** (Bei 11-30: CPU-type load limits were also exceeded in CDNG and Sensor Lab made them work). Stock code alone cannot (boot LV budget, quality table). | Load 1.97× (23.98) / 2.47× (29.97) the stock maximum. Level 5.1 is claimed but MaxFS is exceeded. LV 133.6 MB > 79.1 at boot. Work 1.42× [驗 numbers]. | Would need a larger LV budget (boot-time ctor), a larger work pool, a rate ≤ about 12 fps (≈ stock load), and decoders that accept > level 5.2. | High. Many players' H.264 decoders stop at 4096×2304 [推]. |
| **FPS = stock carriers at UHD / FHD** | **Yes** | stock | VMAX floor (§4 gate 4) | — |
| **FPS = SDK rates stock does not offer** (UHD 48 / 50 / 59.94, FHD 239.76, HD 239.76) | Table-wise yes (SDK enum and timescale exist). Load: **UHD 48 / 60 and FHD 240 are 1.6–2.0× the stock maximum.** HD 1280×720 240 is 0.88×, and is on the SDK's own size list. | `C06B1780`, `C2EF6AA4`, `C0720C78` [驗]. Quality lookup falls back for all of them [驗]. Level: UHD60 → 5.2, FHD240 → forced 3.2 [驗]. | Own quality row. LV key / table row for the rate (no `UHD48` MOV row). For HD: an HD LV row. | UHD 48+ / FHD 240: unknown whether the encoder keeps up [推 no]. Needs a live single-take test. |
| **FPS = non-SDK rate** (43.665 …) | **Needs hooks** (muxer + codec rate); stock code asserts on unknown enums. Feasibility untested. | 11 enums only; app enum 5 / ≥ 12 → ASSERT [驗]. | Hook timescale / delta (`C0720C78`, `C071E700`, `C071E728`), the codec rate (`C0725A38`, rate control / level), the time code. Alternative without hooks: keep the carrier and let the file play at the carrier (off-speed, audio wrong) [推]. | High (several code paths, A/V sync). Whether MOV encodes every sensor frame when the sensor is faster than the carrier is unknown. |
| **High fps** (> stock max) | See the two rows above. FHD 119.88 is the stock top at the same load as UHD 29.97. | [驗 numbers] | — | — |
| **Bits / AD 14-bit (1:1) or 10-bit AD** | **Probably yes** [推]: no MOV-side reader of the mode's bits was found. | The canvas copier `C0434EF8` reads canvas words, its own object and lens data (`C032C900(0x77)`), not the mode's META bits [驗 decomp of that function; other MOV-path code not searched]. Sensor Lab's 14-bit 1:1 CDNG take ran with the virtual 14-bit mode as the imager mode (`validation/2026-10-30-v1-live2` item 13: mode 230, true 14-bit DNG) [機]. What the LCD's YUV path showed during it is not logged, so "the YUV pipe takes 14-bit AD" is [推]. MOV output stays H.264 8-bit 4:2:0 (stock SPS). | A MOV-standby step first (L1) with a 14-bit recipe; then one take. | Medium: gain / NR tables tuned for 12-bit rows. "14-bit" gives nothing visible in an 8-bit H.264 except maybe less noise. |
| **Binning / merge** (2×2, 3×3) | **Yes** | Stock MOV runs 2×2 (FHD) and 3×3 (standby) windows. `FC/100` = bin [驗 §2]. | §4 formula | Low |
| **Anisotropic merge** (1×2, 1×3, 2×3) | **Possibly**: H and V zoom are separate words (`0x60` / `0xD0`). | Every stock MOV row has `0x60 = 0xD0` [驗]. Never run. | The formula with zh ≠ zv. | Medium–high (untried scaler mode). |
| **Anamorphic** | **Desqueezed in camera: possibly** (separate H / V zoom, as above). **Squeezed + flagged: not in stock code.** | SAR code (`C070C7B0`) exists only for 1440×1080 and SD sizes. The muxer writes no `pasp` [驗]. | Desqueeze: the formula. Flag: set the SAR register bits (code → `aspect_ratio_idc` mapping unknown) and/or add `pasp` to the sample description (`C071FCD8`). | Medium / high |
| **EIS** | **Probably yes on a virtual readout** [推], by formula. | EIS = same mode, visible × 0.8, 4 flags (`0x48 0x4C 0x54 0xA0`), on all 11 stock EIS rows [驗]. EisParamMgr `C042F700` gives the ISP the focal length and constants, no pid / mode [驗 decomp]. | MOV canvas: visible = 0.8 × the non-EIS visible (encoder ×1.25), flags 1. The ISP's gyro-to-pixel scale for a binned / cropped readout must be found (`C01D20D8` and the flag readers). | Medium: wrong scale = wrong correction (not a freeze) [推]. EIS + CROP in stock uses a different pattern (full mode, 4816×2710 cut). |
| **Stock CROP switch** | Superset already: Sensor Lab DC covers it. | CROP = a cropped mode + cut geometry, nothing else [驗]. | Grey CROP out, or treat it as "DC = stock crop window" (§8 Q3). | Low |

### 10.3 What v2 would need, in order (no product code yet)

1. **The quality-row hook.** It is the gate for anything but 3840×2160 / 1920×1080 at stock rates. Without it a new
   height **freezes** at REC start. It is offline-testable with the same harness (run `C0389CA8` → `C0388680` with
   our row).
2. Set the size in the setting `+0/+4` in a way the UI does not overwrite, and give H_MOV a base row for any size
   (do not use the LV key's "FHD").
3. LV output size for non-UHD / FHD (the `C0437630` / channel-0 descriptor path) and the LV budget check against the
   boot-time 79.1 MB.
4. First new output: **DCI 4096×2160 at 23.98 / 24 / 25**, or **3840×1608 at ≤ 29.97**. Both are below the stock
   encoder load and the LV budget.
5. Only after that: UHD 48 / 59.94, non-SDK rates, 6K. For each, a single live take decides whether the encoder keeps
   up. No amount of offline work settles that.

### 10.4 沒測什麼 (not tested, §10)

- Nothing on the camera. No non-stock size or rate went through the encoder, muxer or player.
- The encoder's real throughput, line-width limit and work-pool size are unknown. "≈ 1 M MB/s" is where stock stops,
  not a measured limit. The encoder control program is not emulated.
- Level code → `level_idc` is checked against one stock SPS only (FHD 29.97). The SAR code → `aspect_ratio_idc`
  mapping is not known.
- Not traced to the writer: the runtime LV output size, and the muxer config's W / H.
- EIS gyro scaling on binned / cropped readouts is unknown.
- What MOV does when the sensor rate ≠ the carrier (drop or encode every frame) is unknown.
- The 6K / DCI / 2.39 canvases in the LV-byte numbers are hand-made, not `core_mov_plan` output.
- 14-bit: only CDNG takes are on record. That the YUV pipe takes a 14-bit readout is inferred. No MOV canvas has run with a 14-bit mode.

## 沒測什麼 (not tested)

- Nothing on the camera. No MOV canvas of ours has been through MovSigProcess, the ISP, the encoder or the muxer.
- The stock rules are what stock does. Where they would break on the camera is not measured (unlike the CDNG R-rules).
- The allocator that uses the per-kind LV max, and when it runs, was not traced. Gate 3 is a guess at the safe side.
- The runtime path that hands the encoder size to the LV mode was not traced (only the ctor's).
- v5 was run with `cfg+0x16 / +0x46 / +0x50` = 0 (no EIS, no +0x50 branch).
- When the firmware takes the v3 re-find-by-pid branch (F7) is unknown.
- The meanings of cfg[0x25] / [0x26] / [0x45] and of `44` / `F0` / `A4` are guesses from the data and the decomp.
- MOV standby timing (that the general table is asked only at REC start) is from the tables and the existing notes;
  L0 checks it.
- Consumers come from the decomp text. Calls through function pointers and missed Thumb code are not covered.
  Other code that tests pid numbers directly was not searched exhaustively.
- Image quality (gain, NR, colour) of a non-stock readout in the stock MOV row is not examined.
- Coexistence with the LUT sup (it bakes the LUT into MOV) and with hdmi-raw-lab is not examined.

## 11. v1 as built (2026-11-30, Sensor Lab 0.1.1test, OFFLINE ONLY; `validation/20261130-mov-v1-offline/`)

Where the build differs from §0–§9, and why (each [驗] = `apply/test_mov.py` on the real image, or EmuFP):

- **The MOV standby is not the picker.** v3 kind 1 (`FUN_c043b408`, "MOV" + AF + EIS + CROP) searches 0xC0BE4990 with its
  own `FUN_c043cf98` (bl at `C043B598`). `FUN_c043ccf8` (H_PICK) is only ever called on TAB1..3 [驗 decomp: its three
  callers]. §3's "H_PICK: MOV standby → sentry (already)" was never reached on the camera. New hook **H_MOVSBY**
  (`C043B598`, `EB00067E`, K_BL; r6 = the key) hands out the slot's MOV standby entry `{stock kind, spid, mode, the stock
  "MOV" key}`, and **H_V5SBY** (`C043C0F8`, `EB0003E6`: v5's `FUN_c043d098(obj, entry, 0xC0BE4990)`) answers 1 for it, so
  v5 picks the stock movie-standby display block (not +0x268, no 0x511) [驗 v5 run].
- **REC follows the readout that runs (F3 / F3b, solved).** H_MOV answers ours exactly when the running LV profile
  (`*(*(LV_MGR + 8))`) is this slot's MOV standby or record pid and the key is not the CinemaDNG route (+0x24). Never
  busy(). **H_MOVX** at `FUN_c043b988`'s entry (`E92D4070`, K_ENTRY) applies the same rule when the key's +0x25 / +0x26 /
  +0x45 send REC to another table (cfg25, HDMI RAW / HdmiRec, cfg45): ours if ours runs (counted `mov_gap`), else the
  function runs as stock. So REC never switches ours ↔ stock on any of the five routes [驗 RouteTests: every pair of
  12 settings states at standby × at REC, recording flag up and down, through the real v3 / FUN_c043b988 / searchers].
- **Standby is ours only when REC will match.** H_MOVSBY gives ours only in the stock format MOV (settings +0xC ≠ 0, the
  same word FUN_c0436b80 turns into key +0x24), for a slot committed for MOV, and when the key FUN_c0436b80 just refilled
  for this v3 call says: the slot's size, the slot's carrier (key +0x10, W71c1 v2 enum), no EIS / CROP, no +0x25 / +0x26 /
  +0x45. The settings offsets are the firmware's: FUN_c0436b80 run under unicorn [驗 KeyFillTests].
- **The state getter for HDMI / cfg45 / cfg25:** settings = `*0xC3075230` (FUN_c0021c00() + 0x5C); +0xAC → key +0x25;
  `*0xC3033A50 == 1` (FUN_c00178d8() + 0x18 + 0x204) → +0x26; byte +0x184 or word +0x180 → +0x45; +0x39C == 1 → +0x47.
  EmuFP read on Bei's settings: settings at 0xC3074BE8 (= the live HDMI note's ctx), all flags 0.
  What the flags mean (HDMI out, HDR video...) is [推]: MenuItemExpCompHdr writes +0x180 / +0x184, MenuItemHdmi* +0x39C.
- **Commit gates (AP_E_MOV, detail AP_MOV_D_*):** fmt 1 / 2 = the stock size 3840 × 2160 / 1920 × 1080 exactly (the
  quality-row guard: nothing else reaches C0388680), the route flags, EIS, CROP, then the recipe (`apc_mov`): 12-bit AD
  (META +3C), ISP 1 × 1, `core_mov_plan` (isotropic bin 1..3, 16:9 ± 0.5 %, window ≤ 6064 × 3412, z ≤ 1600, raster ≥
  visible + (16, 10)), the output's stock carriers, the VMAX floor at 0..+491.417 ppm (exactly FHD60's stock mode:
  59000000 / 120061), `sok`, `is169`, a stock general row of the key.
- **LV bytes (gate 3)** is not a runtime table: the raster is ≤ the stock scaled raster by construction, and
  FUN_c0435428 / FUN_c0435588 run on our canvas give ≤ the stock row's for every v1 case [驗 FirmwareTests].
- **UI:** FORMAT's MOV option calls the stock format setter MenuAction_w71c1 v73 (`C04AADE0`, as the stock QS tile's
  callback does) and posts MV_RecordingFormat; a post alone changed the variable but not the setting (EmuFP walk 1).
