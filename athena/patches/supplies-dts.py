#!/usr/bin/env python3
# SPDX-License-Identifier: GPL-2.0
"""Name the supplies athena's microphone ADC and touch controller are asked for.

    supplies-dts.py <mt8183-amazon-athena.dts>

Two drivers ask for supplies the DTS does not name, and the regulator core stood a dummy in for each
("supply avdd not found, using dummy regulator"): the TLV320ADC5140's avdd and iovdd, and the
FT5422's iovcc. The DTS's own notes have what is known: the stock device tree gives the ADC no supply
but the fixed regulator on its shutdown line (GPIO166, the node's reset-gpios here), and the touch
controller one supply, vdd, on the PMIC's vmch (its vcc-supply here). So nothing switches these three
rails: they are up whenever the board is. They are described as that, a fixed regulator each, always on,
with no enable line and no voltage (the voltages are not known), as the DTS describes the amplifier's
PVDD. Nothing changes on the board: the drivers' enables and disables reach no hardware, as with the
dummies. Idempotent.
"""
import sys

AFTER = """	/* ---------------- Stage 5: display ---------------- */
"""
RAILS = """	/*
	 * Rails the stock device tree names no regulator for (supplies-dts.py): on
	 * whenever the board is, switched by nothing, their voltages not known.
	 */
	mic_adc_avdd: regulator-mic-adc-avdd {
		compatible = "regulator-fixed";
		regulator-name = "mic_adc_avdd";
		regulator-always-on;
		regulator-boot-on;
	};

	mic_adc_iovdd: regulator-mic-adc-iovdd {
		compatible = "regulator-fixed";
		regulator-name = "mic_adc_iovdd";
		regulator-always-on;
		regulator-boot-on;
	};

	touch_iovcc: regulator-touch-iovcc {
		compatible = "regulator-fixed";
		regulator-name = "touch_iovcc";
		regulator-always-on;
		regulator-boot-on;
	};

"""
EDITS = [
    ("""			compatible = "ti,tlv320adc5140";
			reg = <0x4c>;
""", """			avdd-supply = <&mic_adc_avdd>;
			iovdd-supply = <&mic_adc_iovdd>;
"""),
    ("""		vcc-supply = <&mt6358_vmch_reg>;
		touchscreen-size-x = <1280>;
""", """		iovcc-supply = <&touch_iovcc>;
"""),
]

path = sys.argv[1]
s = open(path).read()
if RAILS in s:
    sys.exit(0)
if s.count(AFTER) != 1 or any(s.count(a) != 1 for a, _ in EDITS):
    sys.exit("supplies-dts: %s: the DTS is not the one expected" % path)
s = s.replace(AFTER, RAILS + AFTER)
for a, b in EDITS:
    s = s.replace(a, a + b)
open(path, "w").write(s)
