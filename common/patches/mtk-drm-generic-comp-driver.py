#!/usr/bin/env python3
# SPDX-License-Identifier: GPL-2.0
"""A driver for the display blocks mediatek-drm drives itself, so their devices are bound.

    mtk-drm-generic-comp-driver.py <linux tree>

mediatek-drm has a component driver for most blocks of the display path, and drives the simple ones
(dither, UFOE, DSC, OD, the postmask, WDMA) from mtk_ddp_comp.c through their nodes, with no driver of
their own. Their platform devices were therefore never bound, and a device that is never bound never
becomes a probed consumer of its suppliers: the power domain controller it names in power-domains waited
for it for ever ("mtk-power-controller ...: sync_state() pending due to 14012000.dither"), and until
sync_state() runs genpd keeps every domain the boot loader left on powered, used or not.

This adds mediatek-disp-generic, a platform driver for those blocks' compatibles. Its probe has nothing
to do: binding is what attaches the block's power domain (held on, as by the other display blocks
without runtime PM) and completes its links. mtk_ddp_comp_init() waits for the device to be bound, as
mediatek-drm waits for its component drivers, so the block's private data is set on a bound device.
Idempotent.
"""
import os
import sys

tree = sys.argv[1]
MARK = "mtk_ddp_generic_driver"


def edit(rel, edits):
    path = os.path.join(tree, rel)
    s = open(path).read()
    if MARK in s:
        return
    for old, new in edits:
        if s.count(old) != 1:
            sys.exit("%s: not where mtk-drm-generic-comp-driver.py expects it:\n%s" % (path, old))
        s = s.replace(old, new)
    open(path, "w").write(s)


# The compatibles of mtk_drm_drv.c's mtk_ddp_comp_dt_ids whose type has no component driver.
edit("drivers/gpu/drm/mediatek/mtk_ddp_comp.c", [
    ("""int mtk_ddp_comp_init(struct device *dev, struct device_node *node, struct mtk_ddp_comp *comp,
		      unsigned int comp_id)
{
""", """/*
 * The blocks this file drives itself have no component driver. This one binds their devices and does
 * nothing else: a bound device has its power domain attached and is a probed consumer of its
 * suppliers, which lets the power domain controller's sync_state() run.
 */
static const struct of_device_id mtk_ddp_generic_dt_ids[] = {
	{ .compatible = "mediatek,mt8167-disp-dither" },
	{ .compatible = "mediatek,mt8183-disp-dither" },
	{ .compatible = "mediatek,mt8195-disp-dsc" },
	{ .compatible = "mediatek,mt8173-disp-od" },
	{ .compatible = "mediatek,mt8192-disp-postmask" },
	{ .compatible = "mediatek,mt8173-disp-ufoe" },
	{ .compatible = "mediatek,mt8173-disp-wdma" },
	{ }
};

static int mtk_ddp_generic_probe(struct platform_device *pdev)
{
	return 0;
}

struct platform_driver mtk_ddp_generic_driver = {
	.probe = mtk_ddp_generic_probe,
	.driver = {
		.name = "mediatek-disp-generic",
		.of_match_table = mtk_ddp_generic_dt_ids,
		.suppress_bind_attrs = true,
	},
};

int mtk_ddp_comp_init(struct device *dev, struct device_node *node, struct mtk_ddp_comp *comp,
		      unsigned int comp_id)
{
"""),
    ("""		return 0;

	priv = devm_kzalloc_obj(dev, *priv);
""", """		return 0;

	/* Its data goes on a bound device: wait for mtk_ddp_generic_driver, as for a component. */
	if (of_match_node(mtk_ddp_generic_dt_ids, node) && !device_is_bound(comp->dev))
		return -EPROBE_DEFER;

	priv = devm_kzalloc_obj(dev, *priv);
"""),
])
edit("drivers/gpu/drm/mediatek/mtk_drm_drv.h", [
    ("""extern struct platform_driver mtk_disp_aal_driver;
""", """extern struct platform_driver mtk_ddp_generic_driver;
extern struct platform_driver mtk_disp_aal_driver;
"""),
])
edit("drivers/gpu/drm/mediatek/mtk_drm_drv.c", [
    ("""static struct platform_driver * const mtk_drm_drivers[] = {
""", """static struct platform_driver * const mtk_drm_drivers[] = {
	&mtk_ddp_generic_driver,
"""),
])
