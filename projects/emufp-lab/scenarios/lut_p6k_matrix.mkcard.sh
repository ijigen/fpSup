#!/bin/sh
# Fresh scenario card for lut_p6k_matrix (LUT writes its library into its own BIN: a run changes the card).
#   sh scenarios/lut_p6k_matrix.mkcard.sh cards/lut0112sc ../lut-sup/cards/20261204-lut0112   (0.1.12test)
#   sh scenarios/lut_p6k_matrix.mkcard.sh cards/lut0111p6k ../lut-sup/cards/20261204-lut0111  (0.1.11test: must FAIL)
# Same base and cube as lut_unset_gamma_bmd (BmdG24.cube: blackmagic-design + gamma24 -> BMD, Gamma unset).
exec sh "$(dirname "$0")/lut_unset_gamma_bmd.mkcard.sh" "$@"
