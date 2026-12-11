#!/usr/bin/env bash
# One-time setup on Ubuntu / WSL2 (block B1).
# Ubuntu's apt Verilator (5.020) is too old for cocotb 2.x, so this builds
# Verilator from source into /opt/verilator. Takes 15-30 min the first time.
set -euo pipefail

VERILATOR_VERSION="${VERILATOR_VERSION:-v5.040}"

sudo apt-get update
sudo apt-get install -y git make autoconf g++ flex bison help2man ccache \
    libfl-dev python3 python3-venv python3-pip gtkwave

if ! /opt/verilator/bin/verilator --version 2>/dev/null | grep -q "${VERILATOR_VERSION#v}"; then
    tmp=$(mktemp -d)
    git clone --depth 1 --branch "$VERILATOR_VERSION" https://github.com/verilator/verilator.git "$tmp/vl"
    cd "$tmp/vl"
    autoconf
    ./configure --prefix=/opt/verilator
    make -j"$(nproc)"
    sudo make install
    cd - >/dev/null
fi

grep -q '/opt/verilator/bin' ~/.bashrc || echo 'export PATH=/opt/verilator/bin:$PATH' >> ~/.bashrc
export PATH=/opt/verilator/bin:$PATH

python3 -m venv .venv
. .venv/bin/activate
pip install -r requirements.txt

verilator --version
echo "Done. Run: source .venv/bin/activate && make test"
