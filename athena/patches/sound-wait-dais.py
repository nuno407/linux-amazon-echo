#!/usr/bin/env python3
# SPDX-License-Identifier: GPL-2.0
"""athena's sound card waits for its links' DAIs before it registers.

    sound-wait-dais.py <linux tree>

The card's driver probed before the AFE had registered its DAIs. The core then registered the card
half-way, found the first link's CPU DAI missing, said so ("mt8183_athena sound: ASoC: CPU DAI DL1 not
registered") and put the probe off. The driver now looks for every link's CPU and codec DAIs first and
defers by itself while one is missing, which is the same wait without the attempt. Idempotent.
"""
import os
import sys

path = os.path.join(sys.argv[1], "sound/soc/mediatek/mt8183/mt8183-athena.c")
OLD = """	ret = devm_snd_soc_register_card(&pdev->dev, card);
out:
"""
NEW = """	/*
	 * Wait for the links' DAIs (the AFE's, the amplifier's, the ADC's): registering the card
	 * before them only has the core find one missing and put the probe off.
	 */
	for_each_card_prelinks(card, i, dai_link) {
		struct snd_soc_dai_link_component *dlc;
		int j;

		for_each_link_cpus(dai_link, j, dlc) {
			if (!snd_soc_find_dai_with_mutex(dlc)) {
				ret = dev_err_probe(&pdev->dev, -EPROBE_DEFER,
						    "waiting for CPU DAI %s\\n", dlc->dai_name);
				goto out;
			}
		}
		for_each_link_codecs(dai_link, j, dlc) {
			if (!snd_soc_find_dai_with_mutex(dlc)) {
				ret = dev_err_probe(&pdev->dev, -EPROBE_DEFER,
						    "waiting for codec DAI %s\\n", dlc->dai_name);
				goto out;
			}
		}
	}

	ret = devm_snd_soc_register_card(&pdev->dev, card);
out:
"""
s = open(path).read()
if NEW in s:
    sys.exit(0)
if s.count(OLD) != 1:
    sys.exit("%s: not where sound-wait-dais.py expects it" % path)
open(path, "w").write(s.replace(OLD, NEW))
