# QNX's Linux host executables are x86_64; use Rosetta in the ARM Colima VM.
# No proprietary SDK, licence or credentials are embedded in this image.
FROM --platform=linux/amd64 ubuntu:22.04
ARG DEBIAN_FRONTEND=noninteractive
RUN apt-get update && apt-get install -y --no-install-recommends \
    ca-certificates curl file cpio unzip xz-utils bzip2 make git python3 bash \
    autoconf automake autoconf-archive libtool pkg-config gettext \
    libgtk-3-0 libxtst6 libxi6 libnss3 libasound2 xvfb dbus-x11 \
    libncurses5 libtinfo5 libxml2 libsqlite3-0 libstdc++6 zlib1g \
    openssh-client sudo cmake ninja-build gcovr \
    && rm -rf /var/lib/apt/lists/*
WORKDIR /work
CMD ["bash"]
