#!/usr/bin/env python3
# SPDX-License-Identifier: GPL-2.0
"""No SDIO reset command for a card its power sequence has just reset.

    mmc-pwrseq-no-sdio-reset.py <linux tree>

Before it identifies a card the MMC core sends the SDIO reset (CMD52, a read and a write of the CCCR's
abort register), "since we do not know if the card is being re-initialized". On athena the card is the
MT7663, behind an mmc-pwrseq-simple that holds its reset line (GPIO68) low until mmc_power_up, a moment
earlier, lets it go: the chip is fresh out of reset, answers no CMD52 before CMD5, and both commands
time out, which mtk-sd reports ("msdc_track_cmd_data: cmd=52 arg=00000C00; host->error=0x00000002" and
arg=80000C08, at every boot). A host with a power sequence has reset its card by that; the command is
left out for it. Idempotent.
"""
import os
import sys

ANCHOR = """	if (!(host->caps2 & MMC_CAP2_NO_SDIO))
		sdio_reset(host);

	mmc_go_idle(host);
"""
PATCHED = """	/* athena: a card behind a power sequence is fresh out of its reset (mmc_power_up) */
	if (!(host->caps2 & MMC_CAP2_NO_SDIO) && !host->pwrseq)
		sdio_reset(host);

	mmc_go_idle(host);
"""

path = os.path.join(sys.argv[1], "drivers/mmc/core/core.c")
src = open(path).read()
if PATCHED in src:
    sys.exit(0)
if src.count(ANCHOR) != 1:
    sys.exit("%s: not where mmc-pwrseq-no-sdio-reset.py expects it" % path)
open(path, "w").write(src.replace(ANCHOR, PATCHED))
