## My Personal Dotfiles

### Preview

![](images/nvim.png)

### Installation

Clone the repository and run the installation script.
The script is safe to run multiple times.

```bash
git clone https://github.com/STARRY-S/dotfiles.git && cd dotfiles

./install.sh
```

By default, the installer asks before overwriting each existing local
configuration or conflicting installation destination. Enter `y` or `yes` to
back up and overwrite it; enter `n` or press Enter to skip it. If input ends,
the configuration is also skipped.

To regenerate local configurations from the tracked examples and replace
conflicting installation destinations without prompting, run:

```bash
./install.sh --force
```

Each replaced file, directory, or symlink is backed up alongside the original
with a `_backup_YYYYMMDD_HHMMSS` suffix (and a numeric suffix if needed).
Symlinks already pointing to the correct location are kept. `--force` resets
customizations in generated local configurations, including `.zshrc.local`.

### Custom Configurations

**For Zsh:**
The installer creates the live `zsh/.zshrc` from `zsh/.zshrc.example`.
External tools can update the ignored live file without changing the tracked example.
Set custom configurations for Zsh in `zsh/.zshrc.local`.

On Linux, Zsh uses kubectl completion registered by `compinit` when available,
and only generates it at startup when no completion is registered.

```bash
# Set up local proxy environment variables
local HTTP_PROXY_ADDR="127.0.0.1"
local HTTP_PROXY_PORT="8080"

# Other custom options...
export KUBECONFIG="${HOME}/.kube/config"
```

**For Neovim:**
Set custom nvim options in the `nvim/lua/config/custom.lua`.

```lua
local proxy = "http://127.0.0.1:8080"
```

**For Bazel on macOS:**
The installer creates `bazel/.bazelrc` from the tracked example file.
It stores Bazel outputs in `~/Library/Caches/bazel`.

**For Karabiner-Elements on macOS:**
The installer copies `karabiner/karabiner.example.json` to `~/.config/karabiner/karabiner.json` and installs the standalone rule into `~/.config/karabiner/assets/complex_modifications/capslock_to_grave.json` (copied rather than symlinked).

- `CapsLock` outputs `` ` `` (`grave_accent_and_tilde`), `Shift+CapsLock` outputs `~`, `Command+CapsLock` keeps `` Command+` ``, and `Option+CapsLock` toggles real `CapsLock` (matching the Linux `xremap` layout).
- Open `Karabiner-Elements.app` to activate or reload the configuration, and ensure **Modify events** is enabled for your keyboards under **Devices**.
- When Chinese/CJK input sources are enabled on macOS, disable **System Settings -> Keyboard -> Text Input -> Input Sources -> Edit -> Use the Caps Lock key to switch to and from ABC** (or run `defaults write -g TISRomanSwitchState -int 0`) so `Option+CapsLock` toggles Caps Lock instead of switching input sources.

**For xremap on Linux:**
The installer links `xremap/config.yml` to `~/.config/xremap/config.yml` on Linux to provide macOS-style keybindings on GNOME Wayland.

- `Ctrl` keeps Cocoa/Emacs cursor movement and editing in GUI applications while remaining native in terminals and Emacs; `Ctrl+Arrows` (and `Ctrl+Super+Arrows`) trigger GNOME window tiling/maximize/restore, and `Ctrl+Shift+Arrows` moves windows across monitors.
- `Alt` acts as `Command` for clipboard, tab, window, application shortcuts, and `Alt+Click` -> `Ctrl+Click` outside code editors (`Alt+Tab` and `Alt+\`` stay native).
- `Super` acts as `Option` when held (word navigation, line movement, `Option+Command` combos, and `Option+Click` in code editors) and opens GNOME Overview when tapped; non-conflicting GNOME `Super` shortcuts (`Super+PageUp/PageDown/Home/End`, `Super+L/A/S/V/M/N/P`, `Super+1..9`) are passed through.
- `Esc` stays native on all keyboards; `CapsLock` acts as `` ` `` (`Grave`), `Shift+CapsLock` outputs `~`, and `Super+CapsLock` (`Option+CapsLock` on Mac-mode keyboards) toggles real `CapsLock`.
- For keyboards kept in hardware Mac mode on a KVM switch (`mac_mode_keyboards`: `RONGYUAN 2.4G Wireless Device`), physical `Super` (`Command`) and `Alt` (`Option`) are swapped in software so the keyboard does not need its physical Win/Mac switch flipped when switching between macOS and Linux.
- Pass `--mouse` when starting `xremap` (e.g., `xremap --watch --mouse ~/.config/xremap/config.yml`) so standalone mice receive the `Alt+Click` and `Option+Click` remappings.
- For editors with integrated terminals (VS Code, Cursor, VSCodium), add the `isLinux`-guarded entries from `xremap/vscode-keybindings.jsonc` to your VS Code `keybindings.json`, and set `"editor.multiCursorModifier": "ctrlCmd"` and `"workbench.list.multiSelectModifier": "alt"` in `settings.json` (plus add both to `"settingsSync.ignoredSettings"` if syncing with macOS) so `Alt+Hover` and `Alt+Click` natively trigger Go to Definition, terminal links, and file/list multi-selection while `Super(held)+Click` adds multi-cursors.

Validate and reload the configuration after editing:

```bash
xremap --validate-config ~/.config/xremap/config.yml
systemctl --user restart xremap
```

**For Magic Trackpad on GNOME (Linux):**
GNOME 51+ supports custom libinput pointer acceleration curves. Use `trackpad/macos-trackpad.py` to apply a smooth 64-point macOS-style acceleration curve on top of `/etc/libinput/local-overrides.quirks` (and install the lightweight GNOME Shell scroll shim once, since Mutter 51 does not yet pass `scroll-speed` under `'custom'`):

```bash
./trackpad/build.sh                # Compile & enable scroll-speed shim (re-login once)
./trackpad/macos-trackpad.py apply # Apply macOS-like curve (backs up original settings)
./trackpad/macos-trackpad.py tune  # Interactive live tuning and A/B comparison
./trackpad/macos-trackpad.py reset # Restore original GNOME default acceleration
```

### License

MIT License

Copyright (c) 2026 STARRY-S

Permission is hereby granted, free of charge, to any person obtaining a copy
of this software and associated documentation files (the "Software"), to deal
in the Software without restriction, including without limitation the rights
to use, copy, modify, merge, publish, distribute, sublicense, and/or sell
copies of the Software, and to permit persons to whom the Software is
furnished to do so, subject to the following conditions:

The above copyright notice and this permission notice shall be included in all
copies or substantial portions of the Software.

THE SOFTWARE IS PROVIDED "AS IS", WITHOUT WARRANTY OF ANY KIND, EXPRESS OR
IMPLIED, INCLUDING BUT NOT LIMITED TO THE WARRANTIES OF MERCHANTABILITY,
FITNESS FOR A PARTICULAR PURPOSE AND NONINFRINGEMENT. IN NO EVENT SHALL THE
AUTHORS OR COPYRIGHT HOLDERS BE LIABLE FOR ANY CLAIM, DAMAGES OR OTHER
LIABILITY, WHETHER IN AN ACTION OF CONTRACT, TORT OR OTHERWISE, ARISING FROM,
OUT OF OR IN CONNECTION WITH THE SOFTWARE OR THE USE OR OTHER DEALINGS IN THE
SOFTWARE.
