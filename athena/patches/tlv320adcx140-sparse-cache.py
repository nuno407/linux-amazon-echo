#!/usr/bin/env python3
# SPDX-License-Identifier: GPL-2.0
"""Keep the TLV320ADCx140's register cache to the registers it knows.

    tlv320adcx140-sparse-cache.py <linux tree>

The codec driver uses regmap's flat cache, which holds a zero for every register it was given no
default for. Two writable registers have none (0x7b, the phase calibration, and 0x7e): the first time
the ADC is powered, regcache_sync read them from the cache and wrote those zeros to the chip, and
regmap warned "using zero-initialized flat cache, this may cause unexpected behavior". With the sparse
flat cache (REGCACHE_FLAT_S, what regmap asks drivers to move to) a register is cached once it has a
default or has been written, and the sync leaves the others as the chip has them. The driver writes
the phase calibration itself each time it powers the ADC (adcx140_pwr_ctrl). Idempotent.
"""
import os
import sys

ANCHOR = """	.num_reg_defaults = ARRAY_SIZE(adcx140_reg_defaults),
	.cache_type = REGCACHE_FLAT,
"""
PATCHED = ANCHOR.replace("REGCACHE_FLAT,", "REGCACHE_FLAT_S,")

path = os.path.join(sys.argv[1], "sound/soc/codecs/tlv320adcx140.c")
src = open(path).read()
if PATCHED in src:
    sys.exit(0)
if src.count(ANCHOR) != 1:
    sys.exit("%s: not where tlv320adcx140-sparse-cache.py expects it" % path)
open(path, "w").write(src.replace(ANCHOR, PATCHED))
