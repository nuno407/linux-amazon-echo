#!/usr/bin/env python3
# SPDX-License-Identifier: GPL-2.0
"""Start mediatek-drm's overlays with their interrupts off, as it starts the RDMAs.

    mtk-ovl-irq-off.py <linux tree>

mtk_crtc gives every component of a CRTC's path its vblank callback and turns the frame interrupt on
in the first one only (the first overlay). The overlay driver takes its interrupt enable register as it
finds it, and athena's boot loader leaves the frame interrupt of the second overlay (OVL0_2L) on: both
overlays then called the CRTC's vblank handler, twice a frame. DRM counted two vblanks a frame, and the
CRTC's CMDQ watch, which gives a plane update three vblanks, gave it one frame and a half: an update
sent late in a frame and done at the end of the next one was logged as "CMDQ execute command timeout!",
a few times an hour with the screen redrawn once a second (read on two units: /proc/interrupts counted
61 interrupts a second on each overlay).

mtk_disp_rdma's probe disables and clears its interrupts before it asks for the line. The overlay's
does the same now, so only the component whose vblank is enabled raises one. Idempotent.
"""
import os
import sys

ANCHOR = """	ret = devm_request_irq(dev, irq, mtk_disp_ovl_irq_handler,
			       IRQF_TRIGGER_NONE, dev_name(dev), priv);
"""
PATCHED = """	/* Disable and clear pending interrupts: a boot loader may leave them on */
	writel(0x0, priv->regs + DISP_REG_OVL_INTEN);
	writel(0x0, priv->regs + DISP_REG_OVL_INTSTA);

""" + ANCHOR

path = os.path.join(sys.argv[1], "drivers/gpu/drm/mediatek/mtk_disp_ovl.c")
src = open(path).read()
if PATCHED in src:
    sys.exit(0)
if src.count(ANCHOR) != 1:
    sys.exit("%s: not where mtk-ovl-irq-off.py expects it" % path)
open(path, "w").write(src.replace(ANCHOR, PATCHED))
