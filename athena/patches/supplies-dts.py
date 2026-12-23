#!/usr/bin/env python3
# SPDX-License-Identifier: GPL-2.0
"""Name the supplies athena's microphone ADC and touch controller are asked for.

    supplies-dts.py <mt8183-amazon-athena.dts>

Two drivers ask for supplies the DTS does not name, and the regulator core stood a dummy in for each
("supply avdd not found, using dummy regulator"): the TLV320ADC5140's avdd and iovdd, and the
FT5422's iovcc.

The ADC's: the DTS's own notes have what is known, that the stock device tree gives the ADC no supply
but the fixed regulator on its shutdown line (GPIO166, the node's reset-gpios here). Nothing switches
its two rails: they are up whenever the board is, and are described as that, a fixed regulator each,
always on, with no enable line and no voltage (the voltages are not known), as the DTS describes the
amplifier's PVDD.

The touch controller's: the stock device tree names one supply, vdd, on the PMIC's vmch (its vcc-supply
here), and nothing for its I/O side. That rail is the PMIC's VSIM1, which the boot loader leaves on at
1.86 V. Measured on a unit (2026-12-23, each of the six rails the core counts as unused switched off
and on in turn from a regulator-output node): with VSIM1 off, and only with it off, the controller
stops answering at 0x38 on its bus, and answers again when it is back. So iovcc is VSIM1, at the voltage
the boot loader set (the driver enables it and asks for no voltage), and the core no longer needs
regulator_ignore_unused to leave it on. Idempotent.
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

"""
EDITS = [
    ("""			compatible = "ti,tlv320adc5140";
			reg = <0x4c>;
""", """			avdd-supply = <&mic_adc_avdd>;
			iovdd-supply = <&mic_adc_iovdd>;
"""),
    ("""		vcc-supply = <&mt6358_vmch_reg>;
		touchscreen-size-x = <1280>;
""", """		iovcc-supply = <&mt6358_vsim1_reg>;	/* 1.86 V from the boot loader (supplies-dts.py) */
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
