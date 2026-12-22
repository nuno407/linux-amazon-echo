#!/usr/bin/env python3
# SPDX-License-Identifier: GPL-2.0
"""Carry the athena base patches (board/patches, written against 6.18.56) over to Linux 7.4. Run
before those patchers; build.sh does. Each step is idempotent.

  jd9365  7.4's jadard,jd9365da-h3 binding lists more panels than 6.18's, so panel/0003 no longer
          applies. The athena compatibles are added to its enum here, in order, which also makes
          patch-display.py skip 0003 (it checks for amazon,athena-jd9365-boe first).
          The driver patch (panel/0004) is applied here too, and its five panel descriptions are moved
          from 6.18's inline `mode` to the `mode_4ln` pointer (7.2 and later). panel/0005 (#187, the
          BOE-new panel's DSI link) is written against 6.18's inline mode and is skipped here: since
          7.2 jd9365-dsi-mode.py gives that panel the boot loader's 478 Mbps line, tried on a unit,
          and mtk-dsi-cmd-clock-lp.py its clock lane; 0005's clock lane in LP between lines and EoT
          packets are not carried over (untried here).
  tcs3400 7.4's tcs3472.c spells things differently from 6.18's. Since 7.2, probe logs through a
          local `dev` and the i2c id table uses `.name =`. Since 7.3 it has the wait time: the header's
          "TODO: wait time" is gone, integration times go through TCS3472_ATIME_TO_US, the
          INT_TIME write loop `continue`s past the other values, and the event period is the whole
          cycle (tcs3472_cycle_time_us, with the wait). patch-tcs3400.py is run with its anchors
          (and the code it puts in their place) translated to that spelling, so its change is
          otherwise upstream's; its two event period edits are left out. The wait-time code
          (the cycle time, sampling_frequency) then gets the chip's step in place of the
          TCS3472's 2.4 ms.
  tas5805m 7.4's tas5805m.c (since 7.3) holds its lock with guard(mutex) and frees the firmware in
          probe with __free(firmware). patch-tas5805m-dsp-slot.py is run here with those spellings
          (do_work's early return without a DSP configuration unlocks nothing; probe's firmware
          path loses its release_firmware calls), and its own run in the series then finds the
          driver patched.

Usage: port-7.4.py KTREE UPSTREAM_PATCHES
"""
import os
import subprocess
import sys

tree, upstream = sys.argv[1], sys.argv[2]

# jd9365: amazon,athena-jd9365-* into the binding's compatible enum, ahead of the other vendors
p = os.path.join(tree, "Documentation/devicetree/bindings/display/panel/jadard,jd9365da-h3.yaml")
s = open(p).read()
if "amazon,athena-jd9365-boe" not in s:
    a = "    items:\n      - enum:\n"
    assert s.count(a) == 1, "jd9365 binding anchor"
    panels = ["kd-hsd", "kd-hsd-new", "boe", "boe-new", "inx"]
    s = s.replace(a, a + "".join(f"          - amazon,athena-jd9365-{x}\n" for x in panels))
    open(p, "w").write(s)

# jd9365: since 7.2 jadard_panel_desc points at its mode (mode_4ln, with an optional mode_2ln) where
# 6.18's held one inline (mode). panel/0004 is applied here and its five descriptions moved to the
# pointer; patch-display.py then finds the driver patched and skips 0004.
p = os.path.join(tree, "drivers/gpu/drm/panel/panel-jadard-jd9365da-h3.c")
s = open(p).read()
if "amazon,athena-jd9365-boe" not in s:
    subprocess.run(["patch", "-p1", "-N", "-s", "--no-backup-if-mismatch", "-i",
                    os.path.join(upstream, "panel/0004-drm-panel-jd9365da-add-amazon-athena-panels.patch")],
                   cwd=tree, check=True)
    s = open(p).read()
inline = "\t.mode = {\n"
if inline in s:
    assert s.count(inline) == 5, ("jd9365 athena descriptions", s.count(inline))
    s = s.replace(inline, "\t.mode_4ln = &(const struct drm_display_mode) {\n")
    open(p, "w").write(s)
# panel/0005: patch-display.py skips it once its marker is in the driver (see above).
boe_new = "static const struct jadard_panel_desc athena_jd_boe_new_desc = {\n"
if "athena: boe-new link" not in s:
    assert s.count(boe_new) == 1, "jd9365 boe-new description"
    s = s.replace(boe_new, "/* athena: boe-new link: jd9365-dsi-mode.py's since 7.2 (port-7.4.py) */\n" + boe_new)
    open(p, "w").write(s)

# tcs3400: run upstream's patcher with 7.4 spellings
DATASHEET = " * Datasheet: http://ams.com/eng/content/download/319364/1117183/file/TCS3472_Datasheet_EN_v2.pdf\n"
Q = "'''"
src = open(os.path.join(upstream, "patch-tcs3400.py")).read()
for old, new in [
    ('dev_info(&client->dev, ', 'dev_info(dev, '),
    ('\t{ "tcs3400" },\t/* athena: TCS3400 */\n\t{ "tcs3472" },',
     '\t{ .name = "tcs3400" },\t/* athena: TCS3400 */\n\t{ .name = "tcs3472" },'),
    ('\t{ "tcs3472" },\n\t{ }\n};\nMODULE_DEVICE_TABLE(i2c, tcs3472_id);',
     '\t{ .name = "tcs3472" },\n\t{ }\n};\nMODULE_DEVICE_TABLE(i2c, tcs3472_id);'),
    # 7.3 dropped the header's TODO (it added the wait time): the note goes after the datasheet
    (" * TODO: wait time\n */\n" + Q + ",", DATASHEET + " */\n" + Q + ","),
    (" * TODO: wait time\n *\n * athena:", DATASHEET + " *\n * athena:"),
    # the integration time through TCS3472_ATIME_TO_US, which the step below makes the chip's
    ("*val2 = (256 - data->atime) * 2400;" + Q, "*val2 = TCS3472_ATIME_TO_US(data->atime);" + Q),
    ("*val2 = (256 - data->atime) * data->chip->atime_step_us;" + Q,
     "*val2 = TCS3472_ATIME_TO_US(data->atime);" + Q),
    ("if (val2 == (256 - i) * 2400) {" + Q, "if (val2 != (256 - i) * 2400)\n\t\t\t\tcontinue;" + Q),
    ("if (val2 == (256 - i) * data->chip->atime_step_us) {" + Q,
     "if (val2 != (256 - i) * data->chip->atime_step_us)\n\t\t\t\tcontinue;" + Q),
    # the event period is tcs3472_cycle_time_us()'s since 7.3: these two edits are left out
    ("    (" + Q + "\t\tperiod = (256 - data->atime) * 2400 *\n\t\t\ttcs3472_intr_pers[data->apers];" + Q
     + ",\n     " + Q + "\t\tperiod = (256 - data->atime) * data->chip->atime_step_us *\n"
     "\t\t\ttcs3472_intr_pers[data->apers];" + Q + "),\n", ""),
    ("    (" + Q + "\t\t\tif (period <= (256 - data->atime) * 2400 *\n\t\t\t\t\ttcs3472_intr_pers[i])" + Q
     + ",\n     " + Q + "\t\t\tif (period <= (256 - data->atime) *\n\t\t\t\t\tdata->chip->atime_step_us *\n"
     "\t\t\t\t\ttcs3472_intr_pers[i])" + Q + "),\n", ""),
]:
    assert old in src, ("patch-tcs3400.py changed", old[:50])
    src = src.replace(old, new)
argv = sys.argv
sys.argv = [os.path.join(upstream, "patch-tcs3400.py"), tree]
exec(compile(src, sys.argv[0], "exec"), {"__name__": "__main__"})
sys.argv = argv

# tcs3400: the cycle time and wait time 7.3 added (WTIME, and 12 times its step with WLONG) count in the
# TCS3472's 2.4 ms. The TCS3400 steps its wait time as its integration time (2.78 ms), so both go
# by the chip's step, and so does the initialization ahead of each integration (one step).
p = os.path.join(tree, "drivers/iio/light/tcs3472.c")
s = open(p).read()
if "athena: TCS3400 timing" not in s:
    for old, new, n in [
        ("#define TCS3472_ATIME_TO_US(atime) (((256) - (atime)) * 2400)\n",
         "/* athena: TCS3400 timing: in the chip's step (2.4 ms, 2.78 ms on the TCS3400) */\n"
         "#define TCS3472_ATIME_TO_US(data, atime) \\\n"
         "\t((256 - (atime)) * (data)->chip->atime_step_us)\n", 1),
        ("TCS3472_ATIME_TO_US(data->atime)", "TCS3472_ATIME_TO_US(data, data->atime)", 3),
        ("\tunsigned int init_us = 2400;\n", "\tunsigned int init_us = data->chip->atime_step_us;\n", 2),
        ("\t\twtime_us = (256 - data->wtime) * 28800;\n",
         "\t\twtime_us = (256 - data->wtime) * 12 * data->chip->atime_step_us;\n", 1),
        ("\t\twtime_us = (256 - data->wtime) * 2400;\n",
         "\t\twtime_us = (256 - data->wtime) * data->chip->atime_step_us;\n", 1),
        ("\tif (wait_us < 2400) {\n", "\tif (wait_us < data->chip->atime_step_us) {\n", 1),
        ("DIV_ROUND_CLOSEST_ULL(wait_us, 2400);",
         "DIV_ROUND_CLOSEST_ULL(wait_us, data->chip->atime_step_us);", 1),
        ("DIV_ROUND_CLOSEST_ULL(wait_us, 28800);",
         "DIV_ROUND_CLOSEST_ULL(wait_us, 12 * data->chip->atime_step_us);", 1),
    ]:
        assert s.count(old) == n, ("tcs3472.c 7.4 timing", old[:50], s.count(old))
        s = s.replace(old, new)
    for left in (" 2400;", "28800;", ", 2400)", "< 2400"):
        assert left not in s, ("tcs3472.c: a 2.4 ms step left", left)
    open(p, "w").write(s)

# tas5805m: run upstream's patcher with 7.4 spellings. Since 7.3 tas5805m.c holds its lock with
# guard(mutex) (so do_work's early return for an amp without a DSP configuration has nothing to
# unlock), and probe frees the firmware with __free(firmware): its `fw` is declared where it is
# requested, and the error paths have no release_firmware. The patcher's own run in the series then
# finds the driver patched and does nothing.
src = open(os.path.join(upstream, "patch-tas5805m-dsp-slot.py")).read()
for old, new in [
    ("\tmutex_lock(&tas5805m->lock);\n\t/* We mustn't", "\tguard(mutex)(&tas5805m->lock);\n\t/* We mustn't"),
    ("\tmutex_lock(&tas5805m->lock);\n"
     "\t/* athena: DSP slot. Without a configuration the amp stays off. */\n"
     "\tif (!tas5805m->dsp_cfg_len) {\n\t\tmutex_unlock(&tas5805m->lock);\n\t\treturn;\n\t}\n",
     "\tguard(mutex)(&tas5805m->lock);\n"
     "\t/* athena: DSP slot. Without a configuration the amp stays off. */\n"
     "\tif (!tas5805m->dsp_cfg_len)\n\t\treturn;\n"),
    ("\tstruct tas5805m_priv *tas5805m;\n\tchar filename[128];\n\tconst char *config_name;\n"
     "\tconst struct firmware *fw;\n\tint ret;\n" + Q + ",",
     "\tstruct tas5805m_priv *tas5805m;\n\tchar filename[128];\n\tconst char *config_name;\n"
     "\tint ret;\n" + Q + ","),
    ("\tret = request_firmware(&fw, filename, dev);\n\tif (ret)\n\t\treturn ret;\n\n"
     "\tif ((fw->size < 2) || (fw->size & 1)) {\n\t\tdev_err(dev, \"firmware is invalid\\\\n\");\n"
     "\t\trelease_firmware(fw);\n\t\treturn -EINVAL;\n\t}\n\n"
     "\ttas5805m->dsp_cfg_len = fw->size;\n"
     "\ttas5805m->dsp_cfg_data = devm_kmemdup(dev, fw->data, fw->size, GFP_KERNEL);\n"
     "\tif (!tas5805m->dsp_cfg_data) {\n\t\trelease_firmware(fw);\n\t\treturn -ENOMEM;\n\t}\n\n"
     "\trelease_firmware(fw);\n" + Q + ",",
     "\tconst struct firmware *fw __free(firmware) = NULL;\n"
     "\tret = request_firmware(&fw, filename, dev);\n\tif (ret)\n\t\treturn ret;\n\n"
     "\tif ((fw->size < 2) || (fw->size & 1)) {\n\t\tdev_err(dev, \"firmware is invalid\\\\n\");\n"
     "\t\treturn -EINVAL;\n\t}\n\n"
     "\ttas5805m->dsp_cfg_len = fw->size;\n"
     "\ttas5805m->dsp_cfg_data = devm_kmemdup(dev, fw->data, fw->size, GFP_KERNEL);\n"
     "\tif (!tas5805m->dsp_cfg_data)\n\t\treturn -ENOMEM;\n" + Q + ","),
]:
    assert src.count(old) == 1, ("patch-tas5805m-dsp-slot.py changed", old[:50])
    src = src.replace(old, new)
argv = sys.argv
sys.argv = [os.path.join(upstream, "patch-tas5805m-dsp-slot.py"), tree]
exec(compile(src, sys.argv[0], "exec"), {"__name__": "__main__"})
sys.argv = argv
