#!/bin/sh
# Give the MT8163 AFE's DAI component its own debugfs directory.
#
# mt8163-afe-pcm registers two ASoC components on one device, the PCM platform and the DAIs. A card
# makes each component a debugfs directory named after its device, so the second one failed: "debugfs:
# '11220000.clock-controller:audio-controller' already exists in 'mt8163-cronos'". The DAI component
# gets a debugfs prefix, as mainline's MT8173 AFE gives its two (mt8173-afe-pcm.c, "pcm" and "hdmi"):
# its directory is "dai:<device>". The same change as the 2nd gen Show 8's MT8183 AFE has
# (../../athena/patches/mt8183-afe-debugfs.py). Idempotent.
set -eu
python3 - <<'PY'
import os
from pathlib import Path

p = Path(os.environ.get('KDIR', '/src/linux-7.4')) / 'sound/soc/mediatek/mt8163/mt8163-afe-pcm.c'
old = '''static const struct snd_soc_component_driver mt8163_afe_pcm_dai_component = {
	.name = "mt8163-afe-pcm-dai",
};
'''
new = '''static const struct snd_soc_component_driver mt8163_afe_pcm_dai_component = {
	.name = "mt8163-afe-pcm-dai",
	.debugfs_prefix = "dai",
};
'''
s = p.read_text()
if new not in s:
    if s.count(old) != 1:
        raise SystemExit('mt8163-afe-pcm.c: not where 0018-mt8163-afe-debugfs.sh expects it')
    p.write_text(s.replace(old, new))
PY
