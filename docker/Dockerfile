# The build container, for the host's own architecture. On an arm64 host the kernel is built with the
# native compiler; elsewhere with Debian's aarch64 cross compiler, the same GCC release (the device
# build.sh scripts pick CROSS_COMPILE from uname -m).
FROM debian:bookworm-slim
ARG TARGETARCH
ENV DEBIAN_FRONTEND=noninteractive
RUN apt-get update && apt-get install -y --no-install-recommends \
    build-essential bc bison flex libssl-dev libelf-dev libncurses-dev \
    python3 python3-pip git ca-certificates kmod cpio xz-utils lz4 zstd \
    device-tree-compiler rsync file wget curl pkg-config dwarves patch \
    gcc-arm-none-eabi binutils-arm-none-eabi \
    $([ "$TARGETARCH" = arm64 ] || echo gcc-aarch64-linux-gnu libc6-dev-arm64-cross) \
    && rm -rf /var/lib/apt/lists/*
WORKDIR /work
