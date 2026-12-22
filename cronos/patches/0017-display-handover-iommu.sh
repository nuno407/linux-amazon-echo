#!/bin/sh
# Keep the boot loader's picture readable when the IOMMU takes the display's overlay.
#
# LK leaves the overlay (OVL0, larb0 port 0) scanning out its framebuffer by physical address: one of
# the pages of the 7 MiB at 0x5f900000 it reserves (fb-reserved-memory). When the M4U starts translating
# that port (the larb's first resume, a millisecond before mediatek-drm binds the overlay) the same
# addresses were IOVAs with no mapping: a translation fault for every read until the first modeset, as
# many interrupts as the handler could take in that time (128 at a 7.4 boot, ten of them logged:
# "mtk-iommu 10205000.iommu: fault type=0x5 iova=0x5fa7a000 pa=0x0 master=0x0(larb=0 port=0) layer=0
# read"), and one more some ten seconds later, when the overlay's layer comes back on with the address
# LK left in it, a frame before the first flip's.
#
# The device tree binding for this is a memory region with `iommu-addresses` (reserved-memory.yaml),
# which the IOMMU core maps one to one in the device's domain before it attaches the device:
#  - dts/mt8163-amazon-cronos-display.dtsi has the node, and the overlay's `memory-region` for it;
#  - mtk_iommu (here) reports the regions of a device's memory-region (of_iommu_get_resv_regions), and
#    readies a domain's page table when the domain is allocated rather than at the first attach, since
#    the core maps the direct regions in between (mtk_iommu_map needs the page table and the bank).
# The same change as the 2nd gen Show 8's (../../athena/patches/display-handover.py). The mapping stays
# after mediatek-drm has taken the display over: the memory is LK's, never the kernel's. Idempotent.
set -eu
python3 - <<'PY'
import os
from pathlib import Path

p = Path(os.environ.get('KDIR', '/src/linux-7.4')) / 'drivers/iommu/mtk_iommu.c'

ALLOC = """static struct iommu_domain *mtk_iommu_domain_alloc_paging(struct device *dev)
{
	struct mtk_iommu_domain *dom;

	dom = kzalloc_obj(*dom);
	if (!dom)
		return NULL;
	mutex_init(&dom->mutex);
	dom->domain.pgsize_bitmap = SZ_4K | SZ_64K | SZ_1M | SZ_16M;

	return &dom->domain;
}
"""
ALLOC_PATCHED = """static int mtk_iommu_domain_finalise(struct mtk_iommu_domain *dom,
				     struct mtk_iommu_data *data,
				     unsigned int region_id);

static struct iommu_domain *mtk_iommu_domain_alloc_paging(struct device *dev)
{
	struct mtk_iommu_data *data = dev_iommu_priv_get(dev), *frstdata;
	struct mtk_iommu_domain *dom;
	int region_id, ret;

	dom = kzalloc_obj(*dom);
	if (!dom)
		return NULL;
	mutex_init(&dom->mutex);
	dom->domain.pgsize_bitmap = SZ_4K | SZ_64K | SZ_1M | SZ_16M;

	/*
	 * cronos: the page table and the bank now, not at the first attach: the
	 * core maps a device's direct regions (what a boot loader left it
	 * reading, mtk_iommu_get_resv_regions) before it attaches the device.
	 */
	region_id = mtk_iommu_get_iova_region_id(dev, data->plat_data);
	if (region_id < 0)
		goto err_free;
	/* Data is in the frstdata in sharing pgtable case. */
	frstdata = mtk_iommu_get_frst_data(data->hw_list);
	mutex_lock(&frstdata->mutex);
	ret = mtk_iommu_domain_finalise(dom, frstdata, region_id);
	mutex_unlock(&frstdata->mutex);
	if (ret)
		goto err_free;
	dom->bank = &data->bank[mtk_iommu_get_bank_id(dev, data->plat_data)];

	return &dom->domain;

err_free:
	kfree(dom);
	return NULL;
}
"""
RESV = """	int prot = IOMMU_WRITE | IOMMU_READ;

	if ((int)regionid < 0)
		return;
	curdom = data->plat_data->iova_region + regionid;
"""
RESV_PATCHED = """	int prot = IOMMU_WRITE | IOMMU_READ;

	/* cronos: what the device tree says the device already reads or writes (iommu-addresses) */
	of_iommu_get_resv_regions(dev, head);

	if ((int)regionid < 0)
		return;
	curdom = data->plat_data->iova_region + regionid;
"""
INCLUDE = "#include <linux/of_address.h>\n"
INCLUDE_PATCHED = INCLUDE + "#include <linux/of_iommu.h>\n"

s = p.read_text()
if ALLOC_PATCHED not in s:
    if s.count(ALLOC) != 1 or s.count(RESV) != 1 or s.count(INCLUDE) != 1:
        raise SystemExit('mtk_iommu.c: not where 0017-display-handover-iommu.sh expects it')
    p.write_text(s.replace(ALLOC, ALLOC_PATCHED).replace(RESV, RESV_PATCHED).replace(INCLUDE, INCLUDE_PATCHED))
PY
