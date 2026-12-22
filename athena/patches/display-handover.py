#!/usr/bin/env python3
# SPDX-License-Identifier: GPL-2.0
"""Keep the boot loader's picture readable when the IOMMU takes the display's overlay.

    display-handover.py <linux tree> <mt8183-amazon-athena.dts>

LK leaves the first overlay (OVL0, larb0 port 0) scanning out its framebuffer by physical address: one
of the pages of the 14 MB at 0xbe150000 it reserves (its mblock-4-framebuffer; the first page at one
boot, the second at another). When the M4U starts translating that port (the larb's first resume,
before mediatek-drm's first modeset) the same addresses were IOVAs with no mapping: some thousands of
translation faults in the 35 ms until the modeset (/proc/interrupts on a unit), ten of them logged
("mtk-iommu 10205000.iommu: fault type=0x5 iova=0xbe15fc00 pa=0x0 master=0x0(larb=0 port=0) layer=0
read"), and the overlay reading no picture meanwhile.

The device tree binding for this is a memory region with `iommu-addresses` (reserved-memory.yaml),
which the IOMMU core maps one to one in the device's domain before it attaches the device:

- the DTS: a node with LK's framebuffer and the overlay's `iommu-addresses` for it, and the overlay's
  `memory-region` pointing at it. The node is in /chosen, beside the simple-framebuffer, not in
  /reserved-memory: LK adds its own node there for the same memory, and the board files say a second
  one stops the boot;
- mtk_iommu reports the regions of a device's memory-region (of_iommu_get_resv_regions), and readies
  a domain's page table when the domain is allocated rather than at the first attach, since the core
  maps the direct regions in between (mtk_iommu_map needs the page table and the bank).

The mapping stays after mediatek-drm has taken the display over; the memory is LK's framebuffer,
above the kernel's (mem= on the command line). Idempotent.
"""
import os
import sys

tree, dts = sys.argv[1], sys.argv[2]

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
	 * athena: the page table and the bank now, not at the first attach: the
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

	/* athena: what the device tree says the device already reads or writes (iommu-addresses) */
	of_iommu_get_resv_regions(dev, head);

	if ((int)regionid < 0)
		return;
	curdom = data->plat_data->iova_region + regionid;
"""
INCLUDE = "#include <linux/of_address.h>\n"
INCLUDE_PATCHED = INCLUDE + "#include <linux/of_iommu.h>\n"

path = os.path.join(tree, "drivers/iommu/mtk_iommu.c")
src = open(path).read()
if ALLOC_PATCHED not in src:
    if src.count(ALLOC) != 1 or src.count(RESV) != 1 or src.count(INCLUDE) != 1:
        sys.exit("%s: not where display-handover.py expects it" % path)
    src = src.replace(ALLOC, ALLOC_PATCHED).replace(RESV, RESV_PATCHED).replace(INCLUDE, INCLUDE_PATCHED)
    open(path, "w").write(src)

FB = """			status = "okay";
		};
	};

	/*
	 * LK rewrites this node at boot."""
FB_PATCHED = """			status = "okay";
		};

		/*
		 * All of LK's framebuffer (its mblock-4-framebuffer), which its
		 * overlay reads at these addresses: mapped one to one for it
		 * (display-handover.py). Here and not in /reserved-memory, where LK
		 * adds its own node for it.
		 */
		boot_framebuffer: boot-framebuffer@be150000 {
			reg = <0 0xbe150000 0 0xdb0000>;
			iommu-addresses = <&ovl0 0 0xbe150000 0 0xdb0000>;
		};
	};

	/*
	 * LK rewrites this node at boot."""
OVL = """
/* The boot loader's picture, which this overlay scans out until the first modeset (display-handover.py) */
&ovl0 {
	memory-region = <&boot_framebuffer>;
};
"""
s = open(dts).read()
if FB_PATCHED not in s:
    if s.count(FB) != 1:
        sys.exit("display-handover: %s: the DTS's boot framebuffer is not the one expected" % dts)
    open(dts, "w").write(s.replace(FB, FB_PATCHED) + OVL)
