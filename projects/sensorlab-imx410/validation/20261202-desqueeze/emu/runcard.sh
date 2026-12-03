#!/bin/zsh
# runcard.sh <card-name> <QS-Share BIN> : fresh card = bei-v113dsq's loader/shell + the given QS-Share + the fixture Sensor Lab, then the scenario
set -e
LAB=/Users/dido/Developer.localized/SIGMAfp_re/projects/emufp-lab
C=$LAB/cards/$1
rm -rf $C; mkdir -p $C/fpSup
cp $LAB/cards/bei-v113dsq/AutoRun.txt $C/
for f in LOADER.BIN SUPMGR.BIN USB-Shell_v3.4.0.BIN; do cp $LAB/cards/bei-v113dsq/fpSup/$f $C/fpSup/; done
cp -R $LAB/cards/bei-v113dsq/fpSup/UI $C/fpSup/
cp $2 $C/fpSup/
cp $LAB/private/fixtures-dsq/SensorLab-IMX410_v0.1.3test.BIN $C/fpSup/
cd $LAB && python3 scenario.py scenarios/subqs_change_return.json --card cards/$1 2>&1 | tail -1
