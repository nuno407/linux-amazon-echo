#!/bin/bash
# SPDX-License-Identifier: MIT
#
# cronos/build.sh: build Linux 7.4 for the Echo Show 5 2nd gen (cronos, MT8163): the kernel, the
# device tree and the modules, the MT7668 Wi-Fi module among them. It runs inside the build container;
# ../build.sh starts it there. See README.md.
#
# Environment:
#   WORK       work directory: the kernel tree and its objects (default /src/cronos)
#   CACHE      where downloads are kept (default $WORK/cache)
#   OUT        output directory for the artifacts (default $WORK/out)
#   KTREE      use this unpacked linux-7.4 tree in place instead of a fresh one
#   JOBS       parallel make jobs (default: nproc)
#   OVERLAY    a directory with cronos/overlay.sh, which may add patches, configuration and steps
#              (see README.md, "Overlays")
set -euo pipefail

HERE=$(cd "$(dirname "$0")" && pwd)
PUB=$HERE
WORK=${WORK:-/src/cronos}
JOBS=${JOBS:-$(nproc)}

KVER=7.4
KURL=https://cdn.kernel.org/pub/linux/kernel/v7.x/linux-$KVER.tar.xz
KSHA256=59e4a4492710120c2bbbb4308a230137d40e5c3addfda656ef443153f02c5db6

# Amazon's sources, copied into this repository as they were published (../SOURCES.md): the files of
# its GPL kernel for its MT8163 devices that the patches port, and its MT7668 Wi-Fi driver, built out
# of tree (wifi/build.sh).
AMZ=$HERE/../third_party/amazon-mt8163
WIFI_SRC=$HERE/../third_party/amazon-mt76x8-wifi

# What an overlay may change. The build's identity is fixed, so a build is reproducible; it is what
# `uname -v` says, so move the timestamp on whenever the kernel changes.
SERIES=$HERE/series
CONFIG=$HERE/config/cronos.config
CONFIG_FRAGMENTS=("$HERE/config/drivers.config")
# The device tree the boot image carries, from the tree's arch/arm64/boot/dts/mediatek: the board's,
# dts/mt8163-amazon-cronos-v4.1-display.dts.
DTB_NAME=mt8163-amazon-cronos-v4.1-display
LOCALVERSION=${LOCALVERSION:--cronos}
KBUILD_BUILD_USER=${KBUILD_BUILD_USER:-builder}
KBUILD_BUILD_HOST=${KBUILD_BUILD_HOST:-cronos-build}
KBUILD_BUILD_TIMESTAMP=${KBUILD_BUILD_TIMESTAMP:-2026-12-22 00:00:00 UTC}
KBUILD_BUILD_VERSION=${KBUILD_BUILD_VERSION:-1}
# wifi_module DIR: build the Wi-Fi module against this kernel into DIR/extra. It goes in after
# modules_install has run depmod: the root filesystem loads it by path.
wifi_module() {
	sh "$HERE/wifi/build.sh" "$WIFI_SRC" "$KTREE/out" "${WIFI_BUILD_DIR:-$WORK/wifi}" "$WORK/mt76x8_wlan.ko"
	mkdir -p "$1/extra"
	cp "$WORK/mt76x8_wlan.ko" "$1/extra/"
}
# Called with the installed modules' directory (lib/modules/<release>) before they are packed.
modules_hook() { wifi_module "$1"; }
if [ -n "${OVERLAY:-}" ]; then
	OVL=$(cd "$OVERLAY" && pwd)
	# shellcheck source=/dev/null
	. "$OVL/cronos/overlay.sh"
fi

export ARCH=arm64
if [ "$(uname -m)" != aarch64 ]; then export CROSS_COMPILE=${CROSS_COMPILE-aarch64-linux-gnu-}; fi
export KBUILD_BUILD_USER KBUILD_BUILD_HOST KBUILD_BUILD_TIMESTAMP KBUILD_BUILD_VERSION
export LC_ALL=C TZ=UTC

CACHE=${CACHE:-$WORK/cache}
OUT=${OUT:-$WORK/out}
mkdir -p "$WORK" "$CACHE" "$OUT"
WORK=$(cd "$WORK" && pwd) OUT=$(cd "$OUT" && pwd) CACHE=$(cd "$CACHE" && pwd)

fetch() { # fetch URL DEST SHA256
	if [ ! -f "$2" ] || ! echo "$3  $2" | sha256sum -c --quiet - 2>/dev/null; then
		mkdir -p "$(dirname "$2")"
		curl -sSfL -o "$2.part" "$1"
		mv "$2.part" "$2"
	fi
	echo "$3  $2" | sha256sum -c --quiet - || { echo "sha256 mismatch: $2" >&2; exit 1; }
}

# apply PATCH: apply a patch to the tree once. A tree it was applied to (a marker in .applied/, as later
# steps may change the same files) or that already has it is left alone.
apply() {
	local mark
	mark=$KTREE/.applied/$(basename "$1").$(sha256sum < "$1" | cut -c1-16)
	[ -e "$mark" ] && return 0
	if (cd "$KTREE" && git apply --check "$1" 2>/dev/null); then
		(cd "$KTREE" && git apply "$1")
	elif ! (cd "$KTREE" && git apply --reverse --check "$1" 2>/dev/null); then
		echo "the kernel source does not match $1" >&2
		return 1
	fi
	mkdir -p "$KTREE/.applied" && touch "$mark"
}

# 1. Kernel source
if [ -n "${KTREE:-}" ]; then
	KTREE=$(cd "$KTREE" && pwd)
	# A release's first version has no sublevel in its name (7.4 is 7.4.0).
	case $KVER in *.*.*) sublevel=${KVER##*.};; *) sublevel=0;; esac
	grep -q "^SUBLEVEL = $sublevel$" "$KTREE/Makefile" || { echo "$KTREE is not linux-$KVER" >&2; exit 1; }
else
	fetch "$KURL" "$CACHE/linux-$KVER.tar.xz" "$KSHA256"
	KTREE=$WORK/linux-$KVER
	rm -rf "$KTREE"
	tar -C "$WORK" -xJf "$CACHE/linux-$KVER.tar.xz"
fi

# 2. Patches and board files, one step a line of the series, in order. The scripts find the tree in
# KDIR, and Amazon's kernel files in AMZ.
OVL=${OVL:-}
KDIR=$KTREE
export PUB OVL KTREE KDIR WORK AMZ
export -f apply
while IFS= read -r step; do
	case $step in ''|'#'*) continue;; esac
	(cd "$WORK" && eval "$step") || { echo "series step failed: $step" >&2; exit 1; }
done < "$SERIES"

# 3. Configuration
cd "$KTREE"
mkdir -p out
cp "$CONFIG" out/.config
for frag in "${CONFIG_FRAGMENTS[@]}"; do
	cat "$frag" >> out/.config
done
scripts/config --file out/.config --set-str LOCALVERSION "$LOCALVERSION"
make -s O=out olddefconfig
grep -qxF "CONFIG_LOCALVERSION=\"$LOCALVERSION\"" out/.config || { echo "config check failed: LOCALVERSION" >&2; exit 1; }

# 4. Build. The device tree is padded, which leaves the boot loader room for its own additions.
make -s O=out -j"$JOBS" Image.gz dtbs modules
release=$(make -s O=out kernelrelease)
cp out/arch/arm64/boot/Image.gz "$OUT/Image.gz"
dtc -q -I dtb -O dtb -p 262144 -o "$OUT/cronos.dtb" "out/arch/arm64/boot/dts/mediatek/$DTB_NAME.dtb"
cp out/.config "$OUT/kernel.config"
echo "$release" > "$OUT/kernel.release"

# 5. Modules, as lib/modules/<release> under the root of a tarball
R=$WORK/modules-root
rm -rf "$R"
make -s O=out INSTALL_MOD_PATH="$R" modules_install
rm -f "$R/lib/modules/$release/build" "$R/lib/modules/$release/source"
modules_hook "$R/lib/modules/$release"
tar --sort=name --mtime=@0 --owner=0 --group=0 --numeric-owner -C "$R" -cf - . | gzip -9n > "$OUT/modules.tar.gz"

cd "$OUT"
sha256sum Image.gz cronos.dtb modules.tar.gz kernel.config kernel.release > SHA256SUMS
python3 "$HERE/../common/manifest.py" cronos "$KVER" "$KSHA256" . \
	Image.gz cronos.dtb modules.tar.gz kernel.config kernel.release
cat SHA256SUMS
