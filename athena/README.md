# athena: Echo Show 8, 2nd generation (MediaTek MT8183)

`build.sh` builds Linux 7.4 for the Echo Show 8 2nd gen and packs it into the boot image its boot
loader (MediaTek's LK, "little kernel") starts. `uname -r` says `7.4.0-athena`.

The build starts from the board files in `board/`, written for Linux 6.18 (see "The board files"
below): the device tree, the sound card, the panel tables, the 6.18 patches, the configuration and
the boot image packer. `patches/port-7.4.py` carries those patches over to 7.4, and the other scripts
in `patches/` add what this build changes. [PROVENANCE.md](PROVENANCE.md) lists where each one
comes from.

## The board files

`board/` holds them, as they were published (MIT, see [board/LICENSE](board/LICENSE), with GPL-2.0
patches and drivers and a GPL-2.0 OR MIT device tree, as each file's SPDX line says). Where they come
from is in [PROVENANCE.md](PROVENANCE.md). `build.sh` copies them into the work directory as `base/`
for each build. What those files say, in code and comments, is their authors'.

- `dts/mt8183-amazon-athena.dts`: the board's device tree;
- `athena_defconfig`: the 6.18.56 configuration the build starts from;
- `src/mt8183-athena.c`: the sound card; `src/panel/panel-athena-select.c`: the panel chosen at boot;
- `patches/0001-*.patch`, `patches/panel/`, `patches/patch-*.py`: the 6.18 patches, which the
  series applies (some through `patches/port-7.4.py`);
- `dsp_slot.py`: the amplifier's tuning slot in the device tree (left empty here);
- `mkfwcpio.py`, `pack.py`, `check-boot.py`: the firmware ramdisk, the boot image, and its check.

Our changes to them are in `base-patches/`, applied to that copy:

- `0001-pack-cpuidle.patch`: with `CPUIDLE` set in the environment, `pack.py` leaves `cpuidle.off=1`
  off the command line, for a kernel that can use the CPU idle states (this one, see "CPU idle");
- `0002-check-boot-scp-cpuidle.patch`: `check-boot.py` accepts that command line, and a ramdisk that
  also carries the SCP's firmware (`mediatek/mt8183/scp.img`), which this build adds;
- `0003-pack-no-ignore-unused.patch`: `pack.py`'s command line without `clk_ignore_unused`,
  `pd_ignore_unused` and `regulator_ignore_unused` (see "The kernel log");
- `0004-check-boot-regdb.patch`: `check-boot.py` accepts a ramdisk that also carries the wireless
  regulatory database.

## What works

Each part below works on units that run this kernel with more patches on top (an overlay, see
`../README.md`). The build from this repository alone has those parts and not the others, but has not
been booted on its own yet.

| Part | State |
| --- | --- |
| CPUs (eight cores, two clusters), frequency scaling, thermal throttling | works |
| CPU idle: the cores and the clusters powered off between wakes (`patches/mcdi.py`) | works |
| eMMC, USB | works |
| Display: ILI9881C panel (the default), JD9365 BOE-new panel (`PANEL=jd9365-boe-new`) | works, with brightness |
| Touch screen, volume and mute buttons, camera shutter switch, ambient light sensor (TCS3400) | works |
| Sound: the TAS5805M amplifier, the four microphones, the echo reference | works; the amplifier runs without the unit's own tuning (its slot in the device tree is empty) |
| Wi-Fi and Bluetooth (MT7663 on SDIO) | works, with linux-firmware's firmware; the radio's temperature is read |
| GPU (Mali-G72 MP3, panfrost) | works, 300 to 800 MHz, under the die's thermal zone |
| JPEG encoder (mtk-jpeg) | works |
| SCP (the media co-processor) with linux-firmware's firmware, and the MDP3 scaler and converter through it | works |
| Camera (OmniVision OV13855, `patches/athena-camera.py`): packed 10-bit raw frames, 2112x1568 or the whole 4224x3136 array | works |
| ISP pass 2 in front of the MDP3 (`patches/mdp3-mt8183-isp.py`), face detector (`patches/mtk-fd.py`) | in the tree, not enabled: they need SCP firmware support that is not in this repository |
| Hardware video decoding and encoding, the other media blocks | not in this build |

## Building

    ../build.sh athena

`MCDI_CPUS` chooses the cores that take the CPU idle states (see "CPU idle"): every core by default,
a list like `4,5,6,7` for those cores at CPU level only, or `off`, which leaves every core in WFI and
puts `cpuidle.off=1` on the command line.

`PANEL` picks the panel the device tree drives, as `patches/panel-dts.py` names it: `ili9881c-boe`
(the default) or one of the JD9365 panels, `jd9365-boe-new` and the others. The boot loader names
the unit's panel with `jd936x_id=` on the kernel command line it passes (readable in
`/proc/cmdline`); its low nibble is the variant: 4 `jd9365-boe`, 5 `jd9365-boe-new`, 6 `ili9881c-boe`,
7 `jd9365-inx`. Only the ILI9881C and the JD9365 BOE-new panel have been tried on a unit.
Whichever panel a kernel is built for, `src/panel/panel-athena-select.c` puts the unit's own in
the device tree at boot (by the boot loader's panel name, else by that nibble), and the backlight's
PWM period with it: 25 kHz for the JD9365 BOE-new, 2 kHz for the rest. One kernel built with
`PANEL=jd9365-boe-new` has run both tried panels so (2026-11-17).

The output (`../out/athena` by default):

| File | What it is |
| --- | --- |
| `boot-athena.img` | the boot image: Android boot image header v1, `Image.gz` with the device tree appended, and the ramdisk |
| `Image.gz`, `athena.dtb` | the kernel and the device tree |
| `ramdisk.cpio.gz` | the ramdisk: firmware files only, and no `/init` |
| `kernel.config`, `kernel.release` | the configuration and the release string |
| `config-dropped.txt` | options the 6.18 configuration set that 7.4 no longer has, for review |
| `SHA256SUMS`, `manifest.json` | sums, and the manifest (`../README.md`) |

`board/check-boot.py` (with `base-patches/0002`) checks the boot image before the build finishes.

## The boot image

The kernel has its drivers built in and ships no modules. The ramdisk holds the firmware the drivers
load (MediaTek's MT7663 Wi-Fi and Bluetooth firmware and the SCP firmware, from linux-firmware, under
`LICENCE.mediatek`, and the wireless regulatory database with its signature, from wireless-regdb, under
`LICENSE.wireless-regdb`) and nothing else: the boot loader adds `root=` and `init=` for the system
partition, and the kernel, finding no `/init` in the ramdisk, mounts that and runs it. The image's
header and command line are the base's `pack.py`'s, with `base-patches/`: no `*_ignore_unused`
argument, so the kernel switches off the clocks, power domains and regulators that the boot loader left
on and nothing uses. **A boot loader that replaces the image's command line with its own must leave the
three arguments out too**, or their warnings come back.

The amplifier's tuning has a slot in the device tree (the base's `dsp_slot.py`), left empty: a tuning is
specific to the unit's speaker and is not shipped here. An installer may fill the slot from the
unit's own boot image.

## Carried over to 7.4

`patches/port-7.4.py` runs before the base patches:

| Step | Why |
| --- | --- |
| `jd9365` binding | 7.4's `jadard,jd9365da-h3` binding lists more panels, so `panel/0003` no longer applies. The script adds the five `amazon,athena-jd9365-*` compatibles to the enum itself, and `patch-display.py` then skips 0003. |
| `jd9365` driver | 7.4's `jadard_panel_desc` (since 7.2) points at its mode (`mode_4ln`) where 6.18's held it inline (`mode`). The script applies `panel/0004` and moves its five panel descriptions to the pointer; `patch-display.py` then skips 0004. |
| `tcs3400` | 7.4's `tcs3472.c` logs through a local `dev` in probe, its i2c id table uses `.name =` (both since 7.2), and it has the wait time (since 7.3): integration times through `TCS3472_ATIME_TO_US`, the event period as the whole cycle, a `sampling_frequency`. The script runs `patch-tcs3400.py` with those spellings translated (leaving out its two event period edits, which the cycle time now covers), then gives the cycle and wait time the chip's step (2.78 ms on the TCS3400, 12 times that with WLONG) in place of the TCS3472's 2.4 ms. |
| `tas5805m` | 7.4's `tas5805m.c` (since 7.3) locks with `guard(mutex)` and frees the firmware with `__free(firmware)`. The script runs `patch-tas5805m-dsp-slot.py` with those spellings translated, and its own run in the series then finds the driver patched. |

The configuration is the base's `athena_defconfig`, the 6.18 one, with 7.4's new options at their defaults
(`make olddefconfig`) and the changes in `config`. The build checks the options in `config.want`.

## The JD9365 BOE-new panel

It took four changes, each found on a unit with that panel:

| Patch | What it does | Without it |
| --- | --- | --- |
| `jd9365-dsi-mode.py` | burst video with `MIPI_DSI_MODE_LPM` on the five JD9365 descriptions: panel/0004 sets no mode flags, so its init table went out in high-speed mode | dark screen, no error |
| `mtk-dsi-cmd-clock-lp.py` | mediatek-dsi's clock lane stays in LP (low power) while commands go out, and runs continuously for video | the table takes at some boots only, or the picture flickers |
| `jd9365-dsi-mode.py` (the line) | the boot loader's line: 478 Mbps a lane, HSA/HBP/HFP 56/110/235 bytes (22/32/108-pixel porches at 79.68 MHz) | 415 Mbps and a 34-byte front porch: the picture moved and flickered |
| `panel-dts.py` (backlight) | the display PWM at 25 kHz (a 40 us period) in place of the device tree's 2 kHz | 4% and 100% duty looked the same |

Since 7.4 mainline's mediatek-dsi itself leaves the clock lane's high-speed transmitter off until video
starts for a panel with `MIPI_DSI_MODE_LPM`, and turns it on after it has set the video mode (7.3 turned
it on before the panel's table went out). `mtk-dsi-cmd-clock-lp.py` still sets `HSTX_CKLP_EN` for the
commands and clears it for video, ahead of mainline's step. Not yet tried on a unit on 7.4.

The boot loader's line was read from the DSI and MIPI TX registers it leaves running when the kernel
starts (`patches/mtk-dsi-dump-boot-regs.py`, a diagnostic, not part of the build).
`jd9365-power-mode-log.py` logs the panel's reply to a DCS (display command set) read after the init
table: `panel power mode 0x9c` says the table took, a read that times out says it did not.

## The SCP and the MDP3

The SCP, the MT8183's Cortex-M4 media co-processor, runs linux-firmware's `mediatek/mt8183/scp.img`
(kukui_scp v2.0.13324, the one ChromeOS ships for the MT8183 Chromebooks). `patches/scp-dts.py` turns
it on and puts its memory back at 0x50000000, where that firmware expects it; its console is in
debugfs (`cros_scp/console_log`).

The MDP3 (`/dev/video*` named `mtk-mdp3:m2m`) scales, crops, rotates and converts between YUV and RGB
layouts, planned on the SCP and run by the AP's command engine (GCE). Mainline's driver uses the
shared structures of an SCP firmware that was never published, and every frame failed;
`patches/mdp3-mt8183-cros-abi.py` gives it the layout of the ChromeOS 5.10 kernel, which this firmware
speaks. 1080p NV12 to 720p YUYV runs at well over 25 frames a second for almost no CPU.

## The camera

The OV13855 (13 MP, four-lane CSI-2) runs one fixed path, which `patches/mt8183-athena-camera.c`
drives itself: mainline has no MT8183 sensor interface or ISP driver.

```
OV13855 --4 lanes--> CSI0 D-PHY --> seninf1 --> MUX0 --> CAM2 --> CAMSV1 --IMGO DMA (larb6)--> /dev/videoN
```

| Part | From |
| --- | --- |
| Wiring | the board files' device tree (its camera section): I2C2 address 0x36 (EEPROM at 0x54), reset GPIO102, power-down GPIO177, MCLK on CMMCLK0 (GPIO99), vcama1 2.8 V, vcamd 1.2 V, vcamio 1.8 V, CAMSV1 interrupt 258. `patches/camera-dts.py` replaces that section with the node this driver takes |
| Sensor tables | MediaTek's `ov13855_mipi_raw` imgsensor driver (`sensor_init` and `preview_setting`: 2112x1568 binned, 540 Mbps a lane), with the frame stretched for the exposure; its 15 frames a second `capture_setting` for the whole array, kept at 540 Mbps with a longer line, about 7 frames a second (PROVENANCE.md) |
| D-PHY, seninf, CAMSV | the MT8183 bring-up of BayLibre's MT8365 seninf/CAMSV drivers (github.com/vpavlin/mt8183-camera) |

The video node is `athena-ov13855`: four pixels in five bytes, least significant bits first, the first
pixel blue; `V4L2_CID_EXPOSURE` in lines and `V4L2_CID_ANALOGUE_GAIN` in 1/64. CAMSV's `IMGO_ERR`
(bit 16) stays raised for the whole stream while every frame is whole and correct, so the driver
leaves that interrupt off.

## CPU idle

On athena the CPUs' idle power-down and wake-up are done by the SSPM's MCDI firmware, which only
manages the cores the kernel lists as available in its mailbox. Mainline never writes that list, and a
core that took mainline's PSCI idle state never woke. `patches/mcdi.py` adds `athena-mcdi.c`, which
keeps the list as Amazon's MT8183 kernel does (PROVENANCE.md), and with it every core takes mainline's
CPU-level and cluster-level idle states. If the SSPM's MCDI task does not answer at boot, cpuidle is
turned off and the cores idle in WFI.

## The kernel log

The 7.4 kernel's log had errors and warnings at every boot that had causes in the device tree, the
configuration or a driver. These steps remove the causes; no message is silenced:

| Step | The line | Its cause, and what the step does |
| --- | --- | --- |
| `config` (`ARM_RMM_RSI` off) | `RME: RMM doesn't support RSI version 1.0. Supported range: 0.0-0.0` | 7.4 asks the firmware whether the kernel runs as a Realm guest; the MT8183's cores have no RME and its TF-A answers the call with an error of its own. The option has no use on this SoC. |
| `config` (`MTK_SOCINFO` off) | `mtk-socinfo mtk-socinfo.0.auto: error -ENOENT: Failed to get socinfo data` | The driver identifies the chip by two efuse words that read as zeros here (the secure firmware keeps the efuse from Linux), and mainline's efuse driver registers its device whatever the device tree says. |
| `display-handover.py` | `mtk-iommu 10205000.iommu: fault type=0x5 iova=0xbe...` (ten lines) | The boot loader's picture is scanned out by physical address, and the M4U began translating the overlay before the first modeset. Its framebuffer is now mapped one to one for the overlay (`iommu-addresses`), which mtk_iommu learns to honour. |
| `mtk-ovl-irq-off.py` | `[drm] *ERROR* mtk_crtc 0 CMDQ execute command timeout!` | The boot loader leaves the second overlay's frame interrupt on, so the CRTC saw two vblanks a frame and gave a plane update a frame and a half. The overlays start with their interrupts off, as mainline's RDMAs do. **The vblank rate DRM reports halves, to the panel's real one.** |
| `mmc-pwrseq-no-sdio-reset.py` | `mtk-msdc 11240000.mmc: msdc_track_cmd_data: cmd=52 ...` (two lines) | The MMC core's SDIO reset command, sent to a Wi-Fi chip its power sequence has just reset and which answers nothing before CMD5. |
| `scp-dts.py` | `mtk-mdp3 14001000.dma-controller0: can't get SCP node` | The MDP3's node had no `mediatek,scp`, which the driver asks for before it looks the SCP up by its compatible. |
| `mt8183-afe-debugfs.py` | `debugfs: '11220000.clock-controller:audio-controller' already exists in 'mt8183_athena'` | The AFE registers two ASoC components on one device; the second now has a debugfs prefix (`dai:`). |
| `tlv320adcx140-sparse-cache.py` | `tlv320adcx140-codec 4-004c: using zero-initialized flat cache, this may cause unexpected behavior` | The codec's register cache held zeros for two registers it has no defaults for, and wrote them to the chip at the first power-up. |
| `supplies-dts.py` | `supply avdd/iovdd/iovcc not found, using dummy regulator` | The microphone ADC's rails, which nothing on the board switches, are named as always-on fixed regulators with no enable line. The touch controller's I/O rail is the PMIC's VSIM1 (found on a unit: with VSIM1 off, and with no other rail off, the controller no longer answers on its bus) and is named as that. |
| `mic-bias-dts.py` | none: the four microphones silent, a floor near -101 dBFS in place of the room's (`vaud28: disabling` at 31 s) | The microphones' bias is the PMIC's, fed from VAUD28, and the MT6358 codec that names the rail is not part of the sound card, so without `regulator_ignore_unused` nothing held it. VAUD28 is always on. Measured on two units (2026-12-24): with it on, each microphone reads about -50 dBFS RMS in a quiet room. |
| `base-patches/0003` (the command line), `supplies-dts.py` | `clk: Not disabling unused clocks`, `PM: genpd: Not disabling unused power domains`, `regulator: Not disabling unused regulators` (warnings) | The command line told the kernel to leave on whatever the boot loader had. It no longer does, and nothing needed it but one rail: the touch controller's I/O supply, VSIM1, which had no consumer and now has. **The kernel now gates 83 more clocks, and 30 s after boot switches off five PMIC rails nothing uses** (`vrf12`, `vaux18`, `vbif28`, `vio28`, `vaud28`: one information line each, `vrf12: disabling`, which is the regulator core saying what it did). |
| `mdp3-bind-dma-comps.py`, `../common/patches/mtk-drm-generic-comp-driver.py` | `mtk-power-controller 10006000.syscon:power-controller: sync_state() pending due to 14005000.dma-controller` (and `14006000.mdp3-wdma`, `14012000.dither`) | Three blocks are driven by another device's driver (the MDP3's WROT and WDMA by mtk-mdp3, the dither by mediatek-drm) and their own devices were never bound, so the power domain controller waited for them for ever, and until its `sync_state()` genpd keeps every domain the boot loader left on. The two MDP3 blocks get entries in mtk-mdp3's match table (what mainline does for the MT8195's), and mediatek-drm gets a driver that binds the blocks it drives itself. **The domains nothing uses (the camera's, the ISP's, the encoder's, the decoder's, the VPU's three and the connectivity block's) are now off until a driver asks for them**; they were on from boot to shutdown. |
| `sound-wait-dais.py` | `mt8183_athena sound: ASoC: CPU DAI DL1 not registered` | The card's driver probed before the AFE had registered its DAIs, and the core said so while putting the probe off. The driver looks for its links' DAIs first and defers by itself. |
| `build.sh` (the ramdisk's `regulatory.db`) | `faux_driver regulatory: Direct firmware load for regulatory.db failed with error -2`, `cfg80211: failed to load regulatory.db` | cfg80211 is built in and asks for the database before a root file system is mounted. The ramdisk now carries it (wireless-regdb, pinned by sha256) with its signature. The root file system's copy is still what `iw reg reload` reads. |

Lines that stay, each with a cause outside this kernel: `KASLR disabled due to lack of seed` (the boot
loader passes no `/chosen/kaslr-seed`; the kernel has `CONFIG_RANDOMIZE_BASE` and randomizes as soon as
it is given one); and whatever user space brings on itself (`watchdog: watchdog0: watchdog did not
stop!`, a watchdog daemon closing a watchdog started with `nowayout`; `uses wireless extensions`, a
program using the old Wi-Fi ioctls).

