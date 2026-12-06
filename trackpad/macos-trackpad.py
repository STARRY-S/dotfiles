#!/usr/bin/env python3
"""Configure a macOS-like Magic Trackpad acceleration curve on GNOME (libinput custom profile)."""

from __future__ import annotations

import argparse
import json
import os
import select
import subprocess
import sys
import termios
import tty
from pathlib import Path

SCHEMA = "org.gnome.desktop.peripherals.touchpad"
STATE_DIR = Path.home() / ".local" / "state" / "dotfiles"
BACKUP_FILE = STATE_DIR / "trackpad-backup.json"
CURRENT_FILE = STATE_DIR / "trackpad-current.json"
BUILD_SCRIPT = Path(__file__).resolve().parent / "build.sh"
SHIM_DEST = Path.home() / ".local" / "lib" / "libmutter_scroll_fix.so"

# libinput normalizes custom touchpad speed X-axis to 1000-DPI units/ms (1 inch/ms = 25.4 mm/ms).
UNITS_PER_MS_PER_MM_S = 1.0 / 25.4
STEP_UNITS_PER_MS = 0.25
NUM_POINTS = 64  # libinput caps custom curves at 64 points (covers 0..15.75 units/ms == 0..400 mm/s)
TP_MAGIC_SLOWDOWN = 0.2968  # libinput's internal touchpad slowdown omitted by filter-custom.c

# 10-notch preset scales aligned with macOS System Settings -> Trackpad -> Tracking Speed.
PRESET_SCALES = (0.60, 0.68, 0.76, 0.84, 0.92, 1.00, 1.10, 1.21, 1.33, 1.45)

DEFAULT_PARAMS = {
    "scale": 1.15,      # Overall pointer speed multiplier (adjust in 0.05 steps)
    "scroll": 0.30,     # Two-finger scroll speed (compensates custom profile's missing 0.2968 factor)
    "precision": 0.36,  # Low-speed fine-control floor
    "max_gain": 3.85,   # High-speed fast-flick ceiling
    "midpoint": 4.80,   # Midpoint speed where acceleration ramps up (units/ms)
    "accel": 1.40,      # S-curve exponent (higher = punchier flicks)
}


def run_gsettings(*args: str) -> str:
    """Run a gsettings command and return stripped stdout."""
    proc = subprocess.run(
        ["gsettings", *args],
        check=True,
        capture_output=True,
        text=True,
    )
    return proc.stdout.strip()


def get_gsettings_value(key: str) -> str:
    """Read a key from the GNOME touchpad schema."""
    return run_gsettings("get", SCHEMA, key)


def set_gsettings_value(key: str, value: str) -> None:
    """Write a key to the GNOME touchpad schema."""
    run_gsettings("set", SCHEMA, key, value)


def gain_at(x_units_ms: float, params: dict[str, float]) -> float:
    """Compute macOS-style smooth S-curve gain G(x) at input speed x (units/ms)."""
    if x_units_ms <= 0.0:
        return TP_MAGIC_SLOWDOWN * params["scale"] * params["precision"]
    ratio = x_units_ms / max(params["midpoint"], 0.1)
    powered = ratio ** params["accel"]
    s_fraction = powered / (1.0 + powered)
    base_gain = params["precision"] + (params["max_gain"] - params["precision"]) * s_fraction
    return TP_MAGIC_SLOWDOWN * params["scale"] * base_gain


def build_curve_points(params: dict[str, float]) -> list[float]:
    """Generate 64 monotonically increasing output speeds for libinput's custom profile."""
    points: list[float] = []
    for idx in range(NUM_POINTS):
        x = idx * STEP_UNITS_PER_MS
        y = 0.0 if idx == 0 else x * gain_at(x, params)
        points.append(round(y, 6))
    return points


def format_gvariant_config(step: float, points: list[float], scroll: float) -> str:
    """Format custom-accel-config as a strict GVariant dict where every float includes decimals."""
    # Mutter rejects integers inside <@d>/<@ad>; fixed-point formatting guarantees decimals.
    # Including 'scroll-speed' forces dconf to emit changed::custom-accel-config when scroll changes.
    points_str = ", ".join(f"{val:.6f}" for val in points)
    return (
        f"{{'pointer-step': <@d {step:.4f}>, 'pointer-speeds': <@ad [{points_str}]>, "
        f"'scroll-speed': <@d {scroll:.4f}>}}"
    )


def save_json(path: Path, payload: dict) -> None:
    """Persist JSON state cleanly with parent directory creation."""
    path.parent.mkdir(parents=True, exist_ok=True)
    path.write_text(json.dumps(payload, indent=2) + "\n", encoding="utf-8")


def load_json(path: Path) -> dict | None:
    """Load JSON state if present and valid."""
    if not path.is_file():
        return None
    try:
        return json.loads(path.read_text(encoding="utf-8"))
    except (OSError, json.JSONDecodeError):
        return None


def backup_default_settings() -> None:
    """Save the user's non-custom GNOME touchpad settings once before switching to custom."""
    current_profile = get_gsettings_value("accel-profile").strip("'")
    if current_profile == "custom":
        return

    backup = {
        "accel-profile": current_profile,
        "speed": float(get_gsettings_value("speed")),
        "scroll-speed": float(get_gsettings_value("scroll-speed")),
    }
    save_json(BACKUP_FILE, backup)


def restore_backup_settings() -> tuple[str, float, float]:
    """Restore GNOME's pre-custom profile, speed, and scroll-speed from backup."""
    backup = load_json(BACKUP_FILE)
    profile = str(backup.get("accel-profile", "default")) if backup else "default"
    speed = float(backup.get("speed", 0.0)) if backup else 0.0
    scroll_speed = float(backup.get("scroll-speed", 1.0)) if backup else 1.0
    set_gsettings_value("accel-profile", profile)
    set_gsettings_value("speed", f"{speed:.6f}")
    set_gsettings_value("scroll-speed", f"{scroll_speed:.4f}")
    return profile, speed, scroll_speed


def apply_params(params: dict[str, float], save_state: bool = True) -> list[float]:
    """Apply custom acceleration curve parameters and scroll speed to GNOME touchpad settings."""
    backup_default_settings()
    if save_state:
        # Persist before updating gsettings so libmutter_scroll_fix.so reads the new scroll value.
        save_json(CURRENT_FILE, params)
    points = build_curve_points(params)
    gvariant = format_gvariant_config(STEP_UNITS_PER_MS, points, params["scroll"])
    set_gsettings_value("custom-accel-config", gvariant)
    set_gsettings_value("accel-profile", "custom")
    set_gsettings_value("scroll-speed", f"{params['scroll']:.4f}")
    return points


def load_active_params() -> dict[str, float]:
    """Load saved custom parameters or fall back to calibrated defaults."""
    saved = load_json(CURRENT_FILE)
    merged = dict(DEFAULT_PARAMS)
    if isinstance(saved, dict):
        for key in merged:
            if isinstance(saved.get(key), (int, float)):
                merged[key] = float(saved[key])
    return merged


def print_summary(params: dict[str, float]) -> None:
    """Print current curve parameters, sample gains, and a reproducible apply command."""
    samples_mm_s = (5, 25, 65, 130, 250)
    sample_parts = [
        f"{mm:>3d}mm/s -> {gain_at(mm * UNITS_PER_MS_PER_MM_S, params):.2f}x"
        for mm in samples_mm_s
    ]
    print(
        f"Params: scale={params['scale']:.2f}, scroll={params['scroll']:.2f}, "
        f"precision={params['precision']:.2f}, max_gain={params['max_gain']:.2f}, "
        f"midpoint={params['midpoint']:.2f}, accel={params['accel']:.2f}"
    )
    print("Gain:   " + " | ".join(sample_parts))
    print(
        f"Cmd:    ./trackpad/macos-trackpad.py apply --scale {params['scale']:.2f} "
        f"--scroll {params['scroll']:.2f} --accel {params['accel']:.2f} "
        f"--precision {params['precision']:.2f}"
    )


def cmd_apply(args: argparse.Namespace) -> int:
    """Handle the 'apply' subcommand."""
    params = load_active_params() if args.keep_current else dict(DEFAULT_PARAMS)
    if args.preset is not None:
        params["scale"] = PRESET_SCALES[args.preset - 1]
    if args.mbp_scaling is not None:
        # Maps macOS `com.apple.trackpad.scaling` (typically 0.0 .. 3.0) to overall multiplier.
        params["scale"] = max(0.35, min(2.50, 0.55 + 0.32 * args.mbp_scaling))
    for key in ("scale", "scroll", "precision", "max_gain", "midpoint", "accel"):
        val = getattr(args, key)
        if val is not None:
            params[key] = max(0.05, min(3.00, val)) if key == "scroll" else val

    apply_params(params, save_state=True)
    print("Applied macOS-style custom acceleration curve to GNOME touchpad.")
    print_summary(params)
    return 0


def cmd_status(_args: argparse.Namespace) -> int:
    """Handle the 'status' subcommand."""
    profile = get_gsettings_value("accel-profile").strip("'")
    speed = get_gsettings_value("speed")
    scroll_speed = get_gsettings_value("scroll-speed")
    print(f"GNOME accel-profile: {profile}")
    print(f"GNOME speed slider:  {speed}")
    print(f"GNOME scroll-speed:  {scroll_speed}")
    params = load_active_params()
    if profile == "custom":
        print_summary(params)
    else:
        print("Saved custom params (inactive):")
        print_summary(params)
    if BACKUP_FILE.is_file():
        print(f"Backup file:         {BACKUP_FILE}")
    print(f"Scroll shim:         {'installed' if SHIM_DEST.is_file() else 'not installed'} ({SHIM_DEST})")
    return 0


def cmd_install_scroll_fix(_args: argparse.Namespace) -> int:
    """Compile and register the GNOME Shell libinput scroll-speed shim via build.sh."""
    if not BUILD_SCRIPT.is_file():
        print(f"Build script not found: {BUILD_SCRIPT}", file=sys.stderr)
        return 1
    subprocess.run([str(BUILD_SCRIPT)], check=True)
    return 0


def cmd_uninstall_scroll_fix(_args: argparse.Namespace) -> int:
    """Remove the GNOME Shell libinput scroll-speed shim via build.sh."""
    if not BUILD_SCRIPT.is_file():
        print(f"Build script not found: {BUILD_SCRIPT}", file=sys.stderr)
        return 1
    subprocess.run([str(BUILD_SCRIPT), "--uninstall"], check=True)
    return 0


def cmd_reset(_args: argparse.Namespace) -> int:
    """Handle the 'reset' subcommand, restoring GNOME's pre-custom profile and speeds."""
    profile, speed, scroll_speed = restore_backup_settings()
    print(
        f"Restored GNOME touchpad settings: accel-profile={profile!r}, "
        f"speed={speed:.4f}, scroll-speed={scroll_speed:.2f}"
    )
    return 0


def read_key(fd: int) -> str:
    """Read a single keypress or ANSI arrow escape sequence from a raw TTY."""
    ch = os.read(fd, 1)
    if ch != b"\x1b":
        return ch.decode("utf-8", errors="ignore")
    if not select.select([fd], [], [], 0.03)[0]:
        return "ESC"
    seq = os.read(fd, 2).decode("utf-8", errors="ignore")
    mapping = {"[A": "UP", "[B": "DOWN", "[C": "RIGHT", "[D": "LEFT"}
    return mapping.get(seq, "ESC")


def render_tuner(params: dict[str, float], mode: str) -> None:
    """Render live tuner status in the terminal."""
    sys.stdout.write("\r\033[2K")
    sys.stdout.write(
        f"[{mode:^7}] scale={params['scale']:.2f}  scroll={params['scroll']:.2f}  "
        f"accel={params['accel']:.2f}  prec={params['precision']:.2f}  "
        "(Up/Dn:speed  -/=:scroll  Lt/Rt:curve  [/]:damp  1-9,0:MBP  r:A/B  Enter:save)"
    )
    sys.stdout.flush()


def cmd_tune(_args: argparse.Namespace) -> int:
    """Handle the 'tune' subcommand for interactive live adjustment."""
    if not sys.stdin.isatty():
        print("tune requires an interactive terminal.", file=sys.stderr)
        return 1

    params = load_active_params()
    apply_params(params, save_state=True)
    mode = "custom"

    fd = sys.stdin.fileno()
    old_attrs = termios.tcgetattr(fd)
    print("Live Magic Trackpad tuner active. Move the cursor on the trackpad while adjusting.")
    render_tuner(params, mode)
    try:
        tty.setcbreak(fd)
        while True:
            key = read_key(fd)
            if key in ("\r", "\n", "q", "Q", "ESC"):
                break
            if key in ("r", "R"):
                if mode == "custom":
                    restore_backup_settings()
                    mode = "default"
                else:
                    apply_params(params, save_state=False)
                    mode = "custom"
                render_tuner(params, mode)
                continue

            changed = True
            if key in ("UP", "k", "K"):
                params["scale"] = min(2.50, round(params["scale"] + 0.05, 2))
            elif key in ("DOWN", "j", "J"):
                params["scale"] = max(0.35, round(params["scale"] - 0.05, 2))
            elif key in ("=", "+"):
                params["scroll"] = min(1.50, round(params["scroll"] + 0.02, 2))
            elif key in ("-", "_"):
                params["scroll"] = max(0.06, round(params["scroll"] - 0.02, 2))
            elif key in ("RIGHT", "l", "L"):
                params["accel"] = min(2.50, round(params["accel"] + 0.05, 2))
            elif key in ("LEFT", "h", "H"):
                params["accel"] = max(0.80, round(params["accel"] - 0.05, 2))
            elif key == "]":
                params["precision"] = min(1.20, round(params["precision"] + 0.04, 2))
            elif key == "[":
                params["precision"] = max(0.15, round(params["precision"] - 0.04, 2))
            elif key in "1234567890":
                idx = 9 if key == "0" else int(key) - 1
                params["scale"] = PRESET_SCALES[idx]
            else:
                changed = False

            if changed:
                mode = "custom"
                apply_params(params, save_state=True)
                render_tuner(params, mode)
    finally:
        termios.tcsetattr(fd, termios.TCSADRAIN, old_attrs)
        print()

    if mode == "custom":
        print("Saved active macOS trackpad curve:")
        print_summary(params)
    else:
        print("Left GNOME default profile active (run 'apply' to re-enable custom curve).")
    return 0


def build_parser() -> argparse.ArgumentParser:
    """Build CLI argument parser."""
    parser = argparse.ArgumentParser(
        description="Apply and tune a macOS-like Magic Trackpad acceleration curve on GNOME 51+."
    )
    sub = parser.add_subparsers(dest="command", required=True)

    p_apply = sub.add_parser("apply", help="Apply the macOS-style acceleration curve")
    p_apply.add_argument("--preset", type=int, choices=range(1, 11), help="MBP tracking speed notch (1..10)")
    p_apply.add_argument("--mbp-scaling", type=float, help="Exact macOS `com.apple.trackpad.scaling` value")
    p_apply.add_argument("--scale", type=float, help="Overall pointer gain multiplier")
    p_apply.add_argument("--scroll", type=float, help="Two-finger scroll speed multiplier (default 0.30)")
    p_apply.add_argument("--precision", type=float, help="Low-speed precision floor gain")
    p_apply.add_argument("--max-gain", type=float, dest="max_gain", help="High-speed ceiling gain")
    p_apply.add_argument("--midpoint", type=float, help="Curve inflection speed in units/ms")
    p_apply.add_argument("--accel", type=float, help="S-curve exponent (flick steepness)")
    p_apply.add_argument(
        "--keep-current",
        action="store_true",
        help="Start from last saved parameters instead of defaults",
    )
    p_apply.set_defaults(func=cmd_apply)

    p_tune = sub.add_parser("tune", help="Interactively tune curve while testing on trackpad")
    p_tune.set_defaults(func=cmd_tune)

    p_status = sub.add_parser("status", help="Show current GNOME touchpad acceleration status")
    p_status.set_defaults(func=cmd_status)

    p_reset = sub.add_parser("reset", help="Restore original GNOME default acceleration settings")
    p_reset.set_defaults(func=cmd_reset)

    p_install_fix = sub.add_parser(
        "install-scroll-fix",
        help="Install GNOME Shell shim so custom profile scales two-finger scroll speed",
    )
    p_install_fix.set_defaults(func=cmd_install_scroll_fix)

    p_uninstall_fix = sub.add_parser(
        "uninstall-scroll-fix",
        help="Remove GNOME Shell scroll-speed shim",
    )
    p_uninstall_fix.set_defaults(func=cmd_uninstall_scroll_fix)

    return parser


def main() -> int:
    """Entry point."""
    parser = build_parser()
    args = parser.parse_args()
    return args.func(args)


if __name__ == "__main__":
    raise SystemExit(main())
