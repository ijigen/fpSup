#!/bin/sh
# Fresh scenario card (LUT writes its library into its own BIN: a run changes the card).
#   sh scenarios/lut_unset_gamma_bmd.mkcard.sh cards/lut0110sc ../lut-sup/cards/20261203-lut0110   (0.1.10test)
#   sh scenarios/lut_unset_gamma_bmd.mkcard.sh cards/lut019sc  ../lut-sup/cards/20261203-lut019    (0.1.9test: must FAIL)
# Base: cards/lut019 (loader, COL-Share, SUPMGR, FPSUP.BIN); one cube BmdG24.cube (blackmagic-design + gamma24).
set -e
cd "$(dirname "$0")/.."
card=$1; src=$2
rm -rf "$card"; mkdir -p "$card/fpSup/UI" "$card/fpSup/LUT"
cp cards/lut019/AutoRun.txt "$card/"
cp cards/lut019/fpSup/COL-Share_v0.0.1test.BIN cards/lut019/fpSup/LOADER.BIN cards/lut019/fpSup/SUPMGR.BIN "$card/fpSup/"
cp cards/lut019/fpSup/UI/FPSUP.BIN cards/lut019/fpSup/UI/SUPMGR.BIN "$card/fpSup/UI/"
cp "$src"/fpSup/LUT_v*.BIN "$card/fpSup/"; cp "$src/fpSup/UI/COLOR.BIN" "$card/fpSup/UI/"
printf '# FPSUP_INPUT_COLOR_SPACE blackmagic-design\n# FPSUP_INPUT_GAMMA gamma24\n' > "$card/fpSup/LUT/BmdG24.cube"
tail -n +3 cards/lut019/fpSup/LUT/Plain_G24.cube >> "$card/fpSup/LUT/BmdG24.cube"
