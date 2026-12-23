# cronos: Echo Show 5, 2nd generation (MediaTek MT8163)

`build.sh` builds Linux 7.4 for the Echo Show 5 2nd gen (board revision `pvt_4_1`): the kernel,
the device tree and the modules. `uname -r` says `7.4.0-cronos`.

Mainline Linux has no MT8163 support. `patches/0000-mt8163-linux-7.4.patch` carries it: the clocks,
pin controller, power domains, display, sound and the board device trees of Amazon's MT8163 devices,
from the linux-mtk tree (github.com/bengris32/linux-mtk, branch `mt8163/7.0`, commit
`20951722df6ae1f6fecbfcea0a7d585118a06f3f`), adapted to 7.4. The board itself (its device tree in
`dts/`, the panel, the sound card, the microphones, the secondary cores, CPU idle, the thermal
controller, the video codecs' device and the Wi-Fi driver) follows Amazon's own GPL kernel for its
MT8163 devices (github.com/amazon-oss/android_kernel_amazon_mt8163). [PROVENANCE.md](PROVENANCE.md)
lists where each part comes from.

## What works

The device tree it ships is `dts/mt8163-amazon-cronos-v4.1-display.dts`: linux-mtk's
`mt8163-amazon-cronos.dts` with the board's parts added. Each part below works on units that run
this kernel with more patches on top (an overlay, see `../README.md`); the build from this
repository alone has those parts and not the others, but has not been booted on its own yet.

| Part | State |
| --- | --- |
| The four CPU cores (`mt8163-boot.c`: the boot loader's secure monitor records the entry point and the kernel powers the core through the SPM), frequency scaling, thermal throttling (`0011`) | works |
| CPU idle with the screen on (`mt8163-sodi.c`, SODI): CPU0, the cluster and MCUSYS powered off while the display scans out | off until enabled at run time (`/sys/module/mt8163_sodi/parameters/enable`), and only with one core online |
| Serial console (UART0), eMMC, USB (device mode) | works |
| Display: the ST7701S panel, taken over from the boot loader's picture (`0012`, `0016`) | works, with brightness |
| Touch screen (Goodix GT9xx), volume buttons, privacy switch (`0009`) | works |
| Ambient light sensor (Solteam JSA1214, `0019`, `0020`) | works; user space selects its range (below) |
| GPU (Mali-T720, panfrost), the JPEG encoder (mtk-jpeg) | works |
| Sound: the TAS5805M amplifier (its settings come from `tools/`), the two microphones and the playback loopback through the FPGA on SPI and its TLV320AIC3101 ADC | works, with the firmware `tools/prepare-firmware.py` prepares |
| Wi-Fi (MT7668 on SDIO, Amazon's driver, `wifi/`), as `extra/mt76x8_wlan.ko` | works; the firmware comes from the root filesystem |
| `/dev/Vcodec` (`mt8163-vcodec.ko`), the kernel side of MediaTek's AP-driven H.264 decoder and encoder libraries | the device works; the libraries are not part of this repository |
| Camera | the device tree describes it; its driver is not in this repository |

## Firmware

The drivers load firmware from the root filesystem, which this repository does not ship.
`tools/prepare-firmware.py` puts it together, from the user's own unit and public sources:

    python3 tools/prepare-firmware.py --boot <the unit's stock boot.img> \
        --bluetooth <mt7668pr2h.bin> --regulatory <dir with regulatory.db and .p7s> --output <dir>

It writes `amazon/i2s_to_spi_4ch_v208.bin` and `_v193.bin` (the microphone FPGA's bitstreams, found in
the stock boot image's kernel), `tas5805m/tas5805m_dsp_default.bin` (the amplifier's settings, built
from Amazon's `tas5805m_mono.h`, in `../third_party/amazon-mt8163/`), the two files given, and
a `manifest.json` with their sums.

## Building

    ../build.sh cronos

The output (`../out/cronos` by default):

| File | What it is |
| --- | --- |
| `Image.gz` | the kernel |
| `cronos.dtb` | the device tree, padded to 256 KiB so the boot loader can add to it |
| `modules.tar.gz` | the modules, `lib/modules/<release>/`, ready to unpack into a root filesystem; the Wi-Fi module is in `extra/` |
| `kernel.config`, `kernel.release` | the configuration and the release string |
| `SHA256SUMS`, `manifest.json` | sums, and the manifest (`../README.md`) |

The configuration is `config/cronos.config` with `config/drivers.config`, completed by
`make olddefconfig`. Besides the kernel, which it downloads, the build uses files of Amazon's MT8163
kernel and its Wi-Fi driver, copied into `../third_party/` at pinned commits
([../SOURCES.md](../SOURCES.md)).

## The display patches

- `0012-display-handover.patch`: the overlay engine is reset when DRM takes over the boot loader's
  scanout, so no transaction the boot loader left in flight survives; the gamma block is put in relay
  mode (no lookup table) when no correction is asked for, as the boot loader leaves it; and mmsys gets
  its reset controller.
- `0016-mt8163-display-first-frame.patch`: on the MT8163 the boot loader sometimes leaves the overlay's
  memory read wedged, and the first frame never completes. When the first enable produces no frame,
  DRM powers the pipeline down, resets the SMI (the memory interface) and the overlay if the device
  tree gives their resets, and enables it again, up to three times. Measured over 160 boots of a unit:
  15 needed it, and all 15 came back in the first cycle, with no false trigger.
- `0017-display-handover-iommu.sh`, with the `boot-framebuffer` node of
  `dts/mt8163-amazon-cronos-display.dtsi`: the boot loader's framebuffer (7 MiB at 0x5f900000) is mapped
  one to one for the overlay when the IOMMU takes it, so the overlay goes on reading the boot loader's
  picture until the first modeset (below).

## The light sensor

The JSA1214 is on mainline's `jsa1212` driver, with linux-mtk's support for the part (`0000`) and two
patches from TECHO5's Linux 6.18 kernel for the same board ([PROVENANCE.md](PROVENANCE.md)). It reports
raw counts in `in_illuminance_raw` (12 bits) and the lux a count stands for in `in_illuminance_scale`,
on one of five ranges:

| `in_illuminance_scale` | Range (full scale) |
| --- | --- |
| `0.500000` | 2048, the range the driver starts on |
| `0.250000` | 1024 |
| `0.125000` | 512 |
| `0.062500` | 256, the range Amazon's kernel runs a white unit on |
| `0.031250` | 128, the range Amazon's kernel runs a black unit on |

`in_illuminance_scale_available` lists them, and writing one to `in_illuminance_scale` selects it
(`0020`); any other value is refused. The driver writes the range it starts on to the chip, which
otherwise kept the range of the kernel that ran before a warm reboot. Counts times scale is the bare
sensor's figure, not the room's lux behind this device's cover glass. Amazon's kernel gets the room's
lux from a factory calibration of each unit, taken on Amazon's range (`alscal` in the boot loader's IDME data,
which the boot loader puts in the device tree); a system that wants the room's lux selects that range
and applies the calibration itself, as Amazon's `drivers/misc/mediatek/alsps/jsa1214/jsa1214.c` does.
Measured on a black unit in one light: 10 counts on the widest range, 19, 38, 76 and 152 on the next
four.

`0019` puts back the client data the driver's remove, suspend and resume read, which linux-mtk's
change to the probe dropped: unbinding the sensor dereferenced a null pointer.

## The kernel log

The 7.4 kernel's log had errors and warnings at every boot that had causes in the device tree or a
driver. These steps remove the causes; no kernel message is silenced:

| Step | The line | Its cause, and what the step does |
| --- | --- | --- |
| `0017-display-handover-iommu.sh`, `dts/mt8163-amazon-cronos-display.dtsi` | `mtk-iommu 10205000.iommu: fault type=0x5 iova=0x5fa7a000 pa=0x0 master=0x0(larb=0 port=0) layer=0 read` (ten lines, `mtk_iommu_isr: 117 callbacks suppressed`, and one more some ten seconds later) | The boot loader's picture is scanned out by physical address, and the M4U began translating the overlay a millisecond before the first modeset. Its framebuffer is now mapped one to one for the overlay (`iommu-addresses`), which mtk_iommu learns to honour; `/chosen` gets the `ranges` without which no node in it has an address. Measured on a unit: 23 to 128 IOMMU interrupts a boot before, none after. |
| `0018-mt8163-afe-debugfs.sh` | `debugfs: '11220000.clock-controller:audio-controller' already exists in 'mt8163-cronos'` | The AFE registers two ASoC components on one device; the second now has a debugfs prefix (`dai:`). |
| `dts/mt8163-amazon-cronos-board.dtsi` (`&gic`) | `GIC: GICv2 detected, but range too small and irqchip.gicv2_force_probe not set` | linux-mtk's `mt8163.dtsi` gives the GIC-400's CPU interface 4 KiB; it is 8 KiB, with the deactivate register in the second page. The kernel is started in EL2 and now **splits priority drop from deactivation (EOImode 1)**, as on every GIC-400 board that describes the whole interface. |
| `dts/mt8163-amazon-cronos-board.dtsi` (`&pmic`) | `mt6323-auxadc: Failed to locate of_node [id: -1]`, `mt6323-efuse: Failed to locate of_node [id: -1]` | The PMIC's driver makes a device for its ADC and its efuse, and the PMIC's node had neither. Their drivers are not built: nothing else changes. |
| `amazon-spi-pcm.c` | `SPI driver amazon-spi-pcm has no spi_device_id for amazon,cronos-audio-fpga` | The driver had only its device tree match; it has the SPI id table too. |
| `0016-mt8163-display-first-frame.patch` | `WARNING: drivers/gpu/drm/drm_vblank.c:1332 at drm_crtc_wait_one_vblank`, `[drm] vblank wait timed out on crtc 0`, with a backtrace through `mtk_crtc_first_frame_work`, at each boot where the first frame never completes | The recovery powers the pipeline down, and the CRTC's disable waits for the vblank after which the planes are off: a second's timeout and DRM's warning, since the pipeline it is recovering completes no frame. The recovery now says so (`no_frames`) and the disable does not wait for a vblank that cannot come; any other disable waits as before. The call and the warning are the same in 7.2.13, 7.3.8 and 7.4, so every recovery logged it. The recovery's own check now wants two frame interrupts in 100 ms, not one. |
| `amazon-spi-pcm.c` | `amazon-spi-pcm spi0.0: FPGA overrun (12714), frames 256, mode 2` (thousands in a night) | The FPGA's FIFO holds 16 ms of audio and the reader, a per-CPU work item at the lowest real-time priority, stayed on the CPU the capture was started on, behind any thread of the same priority: a camera driver's, copying a frame for 15 ms at each frame, cost an overrun at every fourth frame of a dark room's 0.43 s exposures (the intervals between the logged overruns are multiples of that, on 7.2.13, 7.3.8 and 7.4 alike). The reader is now an unbound work item at the ordinary real-time priority (`sched_set_fifo`), and gives the priority back when the capture stops. |
| `config/cronos.config` | `/dev/mem` readable and writable over the kernel's RAM (no line of the kernel's; a user-space check reports it) | `CONFIG_STRICT_DEVMEM=y`, as on athena: `/dev/mem` no longer maps system RAM. `CONFIG_IO_STRICT_DEVMEM` stays off, so device registers can still be read for research. |
| `wifi/patches/0007-probe-banners-are-information.patch` | `start mtk_sdio_probe`, `mtk_sdio_probe() done(0)` | The vendor driver's two probe banners, logged as warnings at every boot, are information. The only two messages whose level changes. |

Lines that stay, each with its cause:

- `usb_phy_generic usb_phy_generic.3.auto: dummy supplies not allowed for exclusive requests (id=vbus)`
  (warning): the MUSB glue registers its generic PHY as a platform device with no node, the PHY driver
  asks for an optional VBUS regulator with an exclusive get, and the regulator core warns whenever such
  a request finds nothing. The driver then goes on without one, which is right for a port that is only
  a device. It is mainline's behaviour for every such PHY, not this board's.
- `clk: Not disabling unused clocks`, `PM: genpd: Not disabling unused power domains` (warnings): the
  boot image's command line has `clk_ignore_unused pd_ignore_unused`.
- `mt76x8_wlan: loading out-of-tree module taints kernel` (warning): the Wi-Fi driver is Amazon's, out of
  tree.
- `amazon-spi-pcm spi0.0: FPGA overrun (...)` (error, only while it happens): the microphone FPGA's own
  report that its FIFO overflowed because a frame was read late; samples were lost. Its known cause is
  in the table above; it is a fault report and stays one.
- Information, not faults: `audio-routing not found: using legacy probe` (the card's routes are in its
  driver, not the device tree); `ASoC: CPU DAI amazon-spi-capture not registered` (the card probed before
  the FPGA's driver had registered, and is probed again); `mediatek-mipi-tx 10215000.dsi-phy: can't get
  nvmem_cell_get, ignore it` (no calibration cell is described; the PHY keeps its defaults);
  `sync_state() pending due to 14010000.dither` and `14011000.ufoe` (mediatek-drm drives those two
  blocks itself, so no driver ever binds their nodes); `va: disabling`, `vmc: disabling` (two PMIC
  regulators the boot loader left on and nothing uses, switched off 30 s after boot).
- `[Firmware Bug]: Kernel image misaligned at boot` appears only when the boot loader (LK) starts the
  image itself, at 0x40080000; a second-stage loader that places the kernel on a 2 MiB boundary does
  not bring it.
- What user space brings on itself: `watchdog: watchdog0: watchdog did not stop!` (a watchdog daemon
  closing a watchdog started with `nowayout`), wireless extensions.
