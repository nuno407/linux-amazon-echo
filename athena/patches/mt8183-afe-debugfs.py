#!/usr/bin/env python3
# SPDX-License-Identifier: GPL-2.0
"""Give the MT8183 AFE's DAI component its own debugfs directory.

    mt8183-afe-debugfs.py <linux tree>

mt8183-afe-pcm registers two ASoC components on one device, the PCM platform and the DAIs. A card makes
each component a debugfs directory named after its device, so the second one failed: "debugfs:
'11220000.clock-controller:audio-controller' already exists in 'mt8183_athena'". The DAI component gets
a debugfs prefix, as mainline's MT8173 AFE gives its two (mt8173-afe-pcm.c, "pcm" and "hdmi"): its
directory is "dai:<device>". Idempotent.
"""
import os
import sys

ANCHOR = """static const struct snd_soc_component_driver mt8183_afe_pcm_dai_component = {
	.name = "mt8183-afe-pcm-dai",
};
"""
PATCHED = """static const struct snd_soc_component_driver mt8183_afe_pcm_dai_component = {
	.name = "mt8183-afe-pcm-dai",
	.debugfs_prefix = "dai",
};
"""

path = os.path.join(sys.argv[1], "sound/soc/mediatek/mt8183/mt8183-afe-pcm.c")
src = open(path).read()
if PATCHED in src:
    sys.exit(0)
if src.count(ANCHOR) != 1:
    sys.exit("%s: not where mt8183-afe-debugfs.py expects it" % path)
open(path, "w").write(src.replace(ANCHOR, PATCHED))
