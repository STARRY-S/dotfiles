#!/bin/bash

set -euo pipefail
cd "$(dirname "$0")"

REPO_DIR="$(pwd)"
FORCE=false

for arg in "$@"; do
    case "${arg}" in
        --force) FORCE=true ;;
        -h|--help)
            echo "Usage: $0 [--force]"
            echo "  By default, ask before overwriting existing configurations (Enter skips)."
            echo "  --force  Back up and replace existing configurations with repository defaults."
            exit 0
            ;;
        *)
            echo "Unknown argument: ${arg}" >&2
            exit 1
            ;;
    esac
done

confirm_overwrite() {
    local dest="$1"
    local answer

    if [ "${FORCE}" = true ]; then
        return 0
    fi

    while true; do
        printf 'Existing configuration: %s. Back up and overwrite? [y/N] ' "${dest}" >&2
        if ! IFS= read -r answer; then
            printf '\n' >&2
            return 1
        fi
        case "${answer}" in
            [yY]|[yY][eE][sS]) return 0 ;;
            ""|[nN]|[nN][oO]) return 1 ;;
            *) echo "Please enter y or n (Enter skips)." >&2 ;;
        esac
    done
}

backup_config() {
    local dest="$1"
    local backup_name
    backup_name="${dest}_backup_$(date +%Y%m%d_%H%M%S)"
    local candidate="${backup_name}"
    local suffix=1
    while [ -e "${candidate}" ] || [ -L "${candidate}" ]; do
        candidate="${backup_name}_${suffix}"
        suffix=$((suffix + 1))
    done
    echo "Backing up existing ${dest} to ${candidate}"
    mv "${dest}" "${candidate}"
}

prepare_config() {
    local dest="$1"
    if [ -e "${dest}" ] || [ -L "${dest}" ]; then
        if ! confirm_overwrite "${dest}"; then
            echo "Skipping existing configuration: ${dest}"
            return 1
        fi
        backup_config "${dest}"
    fi
}

# Safely create symlinks with backup
link_config() {
    local src="${REPO_DIR}/$1"
    local dest="$2"
    local dest_dir
    dest_dir="$(dirname "${dest}")"

    mkdir -p "${dest_dir}"

    if [ ! -e "${src}" ]; then
        echo "Warning: Source ${src} not found in repo, skipping..." >&2
        return
    fi

    if [ -L "${dest}" ] && [ "$(readlink "${dest}")" = "${src}" ]; then
        echo "Already linked: ${dest}"
        return
    fi

    if [ -e "${dest}" ] || [ -L "${dest}" ]; then
        if ! confirm_overwrite "${dest}"; then
            echo "Skipping existing configuration: ${dest}"
            return
        fi
        backup_config "${dest}"
    fi

    # Create the symbolic link
    echo "Linking ${1} -> ${dest}"
    ln -sfn "${src}" "${dest}"
}

echo "Starting dotfiles installation..."

if [[ "$(uname -s)" == "Linux" ]]; then
    link_config "fontconfig" "${HOME}/.config/fontconfig"
    link_config "xremap/config.yml" "${HOME}/.config/xremap/config.yml"
fi

if [[ "$(uname -s)" == "Darwin" ]]; then
    if prepare_config "bazel/.bazelrc"; then
        sed "s|@HOME@|${HOME}|g" "bazel/.bazelrc.example" > "bazel/.bazelrc"
    fi
    link_config "bazel/.bazelrc" "${HOME}/.bazelrc"

    # Copy into ~/.config/karabiner instead of symlinking into the repo
    mkdir -p "${HOME}/.config/karabiner/assets/complex_modifications"
    cp "karabiner/assets/complex_modifications/capslock_to_grave.json" \
        "${HOME}/.config/karabiner/assets/complex_modifications/capslock_to_grave.json"
    if prepare_config "${HOME}/.config/karabiner/karabiner.json"; then
        cp "karabiner/karabiner.example.json" "${HOME}/.config/karabiner/karabiner.json"
    fi
fi

if prepare_config "gitconfig/.gitconfig"; then
    cp "gitconfig/.gitconfig.example" "gitconfig/.gitconfig"
fi
if prepare_config "gitconfig/.gitconfig-work"; then
    cp "gitconfig/.gitconfig-work.example" "gitconfig/.gitconfig-work"
fi
link_config "gitconfig/.gitconfig" "${HOME}/.gitconfig"
link_config "gitconfig/.gitconfig-work" "${HOME}/.gitconfig-work"

if prepare_config "nvim/lua/config/custom.lua"; then
    cp "nvim/lua/config/custom.example.lua" "nvim/lua/config/custom.lua"
fi
link_config "nvim" "${HOME}/.config/nvim"

if prepare_config "ssh/config"; then
    cp "ssh/config.example" "ssh/config"
fi
link_config "ssh/config" "${HOME}/.ssh/config"

if prepare_config "starship/starship.toml"; then
    cp "starship/starship.example.toml" "starship/starship.toml"
fi
link_config "starship/starship.toml" "${HOME}/.config/starship.toml"

if prepare_config "zsh/.zshrc"; then
    cp "zsh/.zshrc.example" "zsh/.zshrc"
fi
if prepare_config "zsh/.zshrc.local"; then
    cp "zsh/.zshrc.local.example" "zsh/.zshrc.local"
fi
link_config "zsh/.zshrc" "${HOME}/.zshrc"
link_config "zsh/.zshrc.local" "${HOME}/.zshrc.local"

# Fix strict permissions required by SSH daemon
if [ -f "${HOME}/.ssh/config" ]; then
    chmod 600 "${HOME}/.ssh/config"
fi

echo "Installation complete!"
