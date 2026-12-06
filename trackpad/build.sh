#!/bin/bash

set -euo pipefail

if [[ "$(uname -s)" != "Linux" ]]; then
    echo "Error: trackpad/build.sh is only supported on Linux." >&2
    exit 1
fi

SCRIPT_DIR="$(cd "$(dirname "${BASH_SOURCE[0]}")" && pwd)"
SRC_FILE="${SCRIPT_DIR}/libmutter_scroll_fix.c"
DEST_DIR="${HOME}/.local/lib"
DEST_SO="${DEST_DIR}/libmutter_scroll_fix.so"
SYSTEMD_USER_DIR="${HOME}/.config/systemd/user"
DROPIN_NAME="trackpad-scroll.conf"
DROPIN_UNITS=(
    "org.gnome.Shell@user.service"
    "org.gnome.Shell@wayland.service"
)

usage() {
    cat <<EOF
Usage: $(basename "$0") [--uninstall | --clean | --help]

Compile libmutter_scroll_fix.c and configure GNOME Shell systemd user drop-ins
so libinput applies custom touchpad scroll scaling under accel-profile='custom'.

Options:
  --uninstall, --clean  Remove the compiled library and systemd drop-ins
  -h, --help            Show this help message
EOF
}

uninstall_shim() {
    rm -f "${DEST_SO}" "${DEST_SO}.tmp"

    local unit=""
    for unit in "${DROPIN_UNITS[@]}"; do
        local dropin_dir="${SYSTEMD_USER_DIR}/${unit}.d"
        local dropin_file="${dropin_dir}/${DROPIN_NAME}"
        rm -f "${dropin_file}"
        if [[ -d "${dropin_dir}" ]] && [[ -z "$(ls -A "${dropin_dir}")" ]]; then
            rmdir "${dropin_dir}"
        fi
    done

    if command -v systemctl >/dev/null 2>&1; then
        systemctl --user daemon-reload
    fi

    echo "Removed ${DEST_SO} and GNOME Shell scroll drop-ins."
    echo "Log out and log back in to unload from an active GNOME session."
}

install_shim() {
    if ! command -v gcc >/dev/null 2>&1; then
        echo "Error: gcc is required to compile ${SRC_FILE}." >&2
        exit 1
    fi

    if [[ ! -f "${SRC_FILE}" ]]; then
        echo "Error: Source file not found: ${SRC_FILE}" >&2
        exit 1
    fi

    mkdir -p "${DEST_DIR}"

    # Write to a temporary path and atomically replace so an active gnome-shell mapping stays intact.
    local tmp_so="${DEST_SO}.tmp"
    gcc -shared -fPIC -O2 -Wall -Wextra "${SRC_FILE}" -o "${tmp_so}" -ldl
    mv -f "${tmp_so}" "${DEST_SO}"

    local unit=""
    for unit in "${DROPIN_UNITS[@]}"; do
        local dropin_dir="${SYSTEMD_USER_DIR}/${unit}.d"
        local dropin_file="${dropin_dir}/${DROPIN_NAME}"
        mkdir -p "${dropin_dir}"
        cat > "${dropin_file}" <<EOF
[Service]
Environment="LD_PRELOAD=${DEST_SO}"
EOF
    done

    if command -v systemctl >/dev/null 2>&1; then
        systemctl --user daemon-reload
    fi

    echo "Built and installed ${DEST_SO}"
    echo "Configured GNOME Shell systemd user drop-ins. Log out and log back in once to activate."
}

case "${1:-}" in
    "")
        install_shim
        ;;
    --uninstall|--clean)
        uninstall_shim
        ;;
    -h|--help)
        usage
        ;;
    *)
        echo "Error: Unknown option: $1" >&2
        usage >&2
        exit 1
        ;;
esac
