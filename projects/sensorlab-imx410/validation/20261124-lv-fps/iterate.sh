#!/bin/zsh
# One tuning round: carry the card's settings into a fresh build of the current VERSION, replace the Sensor Lab BIN on
# the card (delete old -> write -> full read-back), restart, screenshot.   ./iterate.sh <old version on card> <tag>
set -e
OLD=$1; TAG=$2
SH=/Users/dido/Developer.localized/SIGMAfp_re/fpSup/fp_usb_shell; D=${0:A:h}
SL=/Users/dido/Developer.localized/SIGMAfp_re/projects/sensorlab-imx410
NEW=$(python3 -c "import ast,re;print(re.search(r\"^VERSION = '([^']+)'\", open('$SL/qs/build_slqs.py').read(), re.M)[1])")
cd $SH
./host/fpsh ping; ./host/fpsh status get is_recording | grep -- '-> 0'
OS=$(./host/fpsh dir '\fpSup' | awk -v n="SensorLab-IMX410_v$OLD.BIN" '$NF==n{print $(NF-1)}')
python3 -B getfile.py "\\fpSup\\SensorLab-IMX410_v$OLD.BIN" $D/card-$OLD.BIN --size $OS | tail -1
(cd $SL/qs && python3 -B build_slqs.py --out $D/build-$TAG --settings-from $D/card-$OLD.BIN | tail -1)
B=$D/build-$TAG/fpSup/SensorLab-IMX410_v$NEW.BIN; S=$(stat -f %z $B)
python3 -B -c "import putfile; print('del', putfile.delete_file('\\\\fpSup\\\\SensorLab-IMX410_v$OLD.BIN'))"
python3 -B putfile.py $B "\\fpSup\\SensorLab-IMX410_v$NEW.BIN" | tail -2
python3 -B getfile.py "\\fpSup\\SensorLab-IMX410_v$NEW.BIN" $D/rb-$TAG.BIN --size $S | tail -1
cmp $D/rb-$TAG.BIN $B && echo SAME
python3 -B ui_drive.py reboot 2>&1 | tail -1
sleep 22; ./host/fpsh ping
python3 -B ui_drive.py where 2>&1 | head -1
python3 -B ui_drive.py shot:$TAG 2>&1 | tail -1
