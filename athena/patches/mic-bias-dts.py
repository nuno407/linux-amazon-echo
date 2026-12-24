#!/usr/bin/env python3
# SPDX-License-Identifier: GPL-2.0
"""Keep the rail of athena's microphone bias on.

    mic-bias-dts.py <mt8183-amazon-athena.dts>

The four microphones are analog, into the TLV320ADC5140, and their bias is not the converter's (its
MICBIAS stays off, as under Fire OS) but the PMIC's, which the boot loader leaves on. The MT6358's
audio block runs from VAUD28. Its codec node names the rail (Avdd-supply), but the codec is not part of
the sound card, so nothing in Linux holds VAUD28, and without regulator_ignore_unused on the command
line the regulator core switches it off 30 s after boot with the other rails it counts as unused: the
converter goes on sampling, with nothing at its inputs (a floor near -101 dBFS in place of the room's
-72). So the rail is described as what the board needs of it: always on. Idempotent.
"""
import sys

AFTER = """&mt6358codec {
	Avdd-supply = <&mt6358_vaud28_reg>;
};
"""
RAIL = """
/*
 * The microphones' bias is the PMIC's, from VAUD28, left on by the boot loader. The codec above is
 * not part of the sound card, so no consumer holds the rail (mic-bias-dts.py).
 */
&mt6358_vaud28_reg {
	regulator-always-on;
};
"""

path = sys.argv[1]
s = open(path).read()
if RAIL in s:
    sys.exit(0)
if s.count(AFTER) != 1 or "&mt6358_vaud28_reg {" in s:
    sys.exit("mic-bias-dts: %s: the DTS is not the one expected" % path)
open(path, "w").write(s.replace(AFTER, AFTER + RAIL))
