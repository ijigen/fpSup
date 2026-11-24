# 2026-11-24/25 — live-view rate text, QS dial guide, QS FPS blank at first open

Camera: fp Ver.5.02, card with Sensor Lab 0.0.16test builds r1..r9 (same name, different bytes while tuning; the
committed bytes are r9 = 263,772 B default-settings hash 9dafb5fb…) and QS-Share 0.0.2test, then 0.0.4test.
Screenshots were in /tmp/fp_ui (not kept); numbers below are measured from them (ink = luminance > 150, 1024x682).

## Live-view rate text (MEDIUM page, 29.97)
| build | what | "29" x / y | fraction + FPS |
|---|---|---|---|
| stock bitmap (boot straight into CINE: the STOCK page) SS3590 | M_fps_3 | 38-75 / 641-668 | dot 82-84, 97 at 90-116, FPS 127-170, y 650-668 |
| r4, agent: text size 38 | SS3593 | 34-72 / 638-665 | text 28 px high (target was 18-19): size reading "12 px at 25" was wrong |
| r5: size 26, INT_DROP 3 | SS3595 | 50-88 / 641-668 | 650-668; plain font, no edge, ink 50-155 |
| r6: decimals = font_S3_ images, FPS text + 8 black copies, white LAST | SS3640 | 39-77 | FPS shows black only |
| r7 = r9: white FIRST | SS3642 | 39-77 / 641-668 | dot 84-88, 97 at 94-121, FPS ~134-167 white with black edge |

Facts: plain-font capitals are 18 px high at size 25, 20 at 28, 28 at 38.  Among sibling objects the EARLIER one
draws on top.  `gui scr set LV_CINE_LARGE` then back does not rebuild the standby page (screen stays MEDIUM, picture
identical): the boot standby page stays the stock one until MENU / QS / STILL<->CINE.

## QS dial guide
SS3652 (before): a black box, left edge..x 450, y 540-608, no readable text, focus on FPS.  Bei: "拿掉吧，他遮擋了畫面".
SS3654 / SS3657 (QSC_F_DIAL_HINT no longer set): no box.

## QS FPS value blank at the first open after boot
- QS-Share 0.0.2test, reboot, first QSON (SS3654): FORMAT/DC/RES drawn, FPS title + "9 recipes" drawn, big value
  blank; `gui gets QSC_V4` blank, QSC_V3 has its markup.  Not the first open (SS3652): 29.97, QSC_V4 full markup.
- QS-Share 0.0.4test + the same Sensor Lab, reboot, first QSON (SS3657): FPS 29.97, QSC_V4 full markup.  One run.

## Not tested
Integer and other rates (30, 23.976, 119.88, tuned), the LARGE page, HDMI, the first-MENU time with the larger page,
the hold-back counters (deferred / retries) on the camera, a second QS open after the fix, other sups' QS tiles,
recording after these changes.  USB: repeated `key QSON` stopped the shell once (third QSON after a reboot); power
switch restart recovered it.  One unexplained picture: SS3641/3642 live view was vertical colour stripes with the
other session's test LUT AHDR_X selected (SS3639, same LUT, was a normal picture); gone after selecting ARRI_709.
