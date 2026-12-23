#!/usr/bin/env python3
# SPDX-License-Identifier: GPL-2.0
"""Bind the MT8183 MDP3's other two DMA blocks, WROT and WDMA, to the MDP3 driver.

    mdp3-bind-dma-comps.py <linux tree>

mtk-mdp3 probes on the first RDMA's node and drives the path's other blocks (the resizers, CCORR, WROT,
WDMA) through their nodes. WROT's and WDMA's nodes name the display power domain, and their platform
devices were never bound: the driver turned their runtime PM on from outside, with no power domain
attached to switch, and the power domain controller waited for the two consumers for ever
("mtk-power-controller ...: sync_state() pending due to 14005000.dma-controller", "... 14006000.mdp3-wdma"),
so genpd kept every domain the boot loader left on powered.

Mainline already has the answer for the MT8195, whose secondary RDMAs and WROTs are in the driver's
match table: a probe on a node that is not the first RDMA's returns at once, leaving a bound device
with its power domain attached, for the main device's runtime PM calls to switch. The MT8183's two get
the same entries. Idempotent.
"""
import os
import sys

OLD = """	{ .compatible = "mediatek,mt8183-mdp3-rdma",
	  .data = &mt8183_mdp_driver_data,
	},
"""
NEW = OLD + """	{ .compatible = "mediatek,mt8183-mdp3-wrot",
	  .data = &mt8183_mdp_driver_data,
	},
	{ .compatible = "mediatek,mt8183-mdp3-wdma",
	  .data = &mt8183_mdp_driver_data,
	},
"""

path = os.path.join(sys.argv[1], "drivers/media/platform/mediatek/mdp3/mtk-mdp3-core.c")
s = open(path).read()
if NEW in s:
    sys.exit(0)
if s.count(OLD) != 1:
    sys.exit("%s: not where mdp3-bind-dma-comps.py expects it" % path)
open(path, "w").write(s.replace(OLD, NEW))
