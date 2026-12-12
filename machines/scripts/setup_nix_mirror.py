#!/usr/bin/env python3
"""
Idempotently configure system-level Nix mirror (Tsinghua / USTC / yazi) and
trusted-users so the very first Nix build on a new machine uses mirrors
immediately instead of warning and falling back to cache.nixos.org.

- On Determinate Nix (where /etc/nix/nix.conf includes nix.custom.conf),
  updates /etc/nix/nix.custom.conf so Determinate upgrades won't overwrite it.
- On Lix / official Nix multi-user installs, updates /etc/nix/nix.conf.
- If already configured (or on single-user Nix / root), exits immediately
  without invoking sudo or restarting nix-daemon.
"""

import argparse
import grp
import os
import pwd
import re
import shutil
import subprocess
import sys
import tempfile
import time
from pathlib import Path

from logger import log_message

DAEMON_SOCKET = Path("/nix/var/nix/daemon-socket/socket")

SUBSTITUTERS = [
    "https://mirrors.tuna.tsinghua.edu.cn/nix-channels/store",
    "https://mirrors.ustc.edu.cn/nix-channels/store",
    "https://yazi.cachix.org",
    "https://cache.nixos.org",
]

TRUSTED_PUBLIC_KEYS = [
    "cache.nixos.org-1:6NCHdD59X431o0gWypbMrAURkbJ16ZPMQFGspcDShjY=",
    "yazi.cachix.org-1:Dcdz63NZKfvUCbDGngQDAZq6kOroIrFoyO064uvLh8k=",
]

BLOCK_START = "# >>> dotfiles nix-mirror >>>"
BLOCK_END = "# <<< dotfiles nix-mirror <<<"


def strip_comment(line: str) -> str:
    return line.split("#", 1)[0].strip()


def resolve_config_files(etc_dir: Path) -> tuple[list[Path], Path]:
    """Return (files_to_read_in_order, target_file_to_edit)."""
    main_conf = etc_dir / "nix.conf"
    custom_conf = etc_dir / "nix.custom.conf"

    includes_custom = False
    if main_conf.is_file():
        for raw_line in main_conf.read_text(
            encoding="utf-8", errors="ignore"
        ).splitlines():
            line = strip_comment(raw_line)
            if re.match(r"^!?include\s+nix\.custom\.conf\b", line):
                includes_custom = True
                break

    if includes_custom:
        read_files = [main_conf]
        if custom_conf.is_file():
            read_files.append(custom_conf)
        return read_files, custom_conf

    read_files = [main_conf] if main_conf.is_file() else []
    return read_files, main_conf


def parse_system_nix_conf(files: list[Path]) -> dict[str, list[str]]:
    """Parse relevant multi-value settings from system nix.conf files."""
    substituters: list[str] = []
    trusted_keys: list[str] = []
    trusted_users: list[str] = ["root"]

    def apply_kv(key: str, tokens: list[str]) -> None:
        nonlocal substituters, trusted_keys, trusted_users
        if key == "substituters":
            substituters = list(tokens)
        elif key == "extra-substituters":
            substituters.extend(tokens)
        elif key == "trusted-public-keys":
            trusted_keys = list(tokens)
        elif key == "extra-trusted-public-keys":
            trusted_keys.extend(tokens)
        elif key == "trusted-users":
            trusted_users = list(tokens)
        elif key == "extra-trusted-users":
            trusted_users.extend(tokens)

    for path in files:
        if not path.is_file():
            continue
        for raw_line in path.read_text(encoding="utf-8", errors="ignore").splitlines():
            line = strip_comment(raw_line)
            if not line or "=" not in line:
                continue
            key, value = line.split("=", 1)
            apply_kv(key.strip(), value.split())

    return {
        "substituters": substituters,
        "trusted-public-keys": trusted_keys,
        "trusted-users": trusted_users,
    }


def user_in_group(username: str, group_name: str) -> bool:
    try:
        pw = pwd.getpwnam(username)
        gr = grp.getgrnam(group_name)
    except KeyError:
        return False
    if pw.pw_gid == gr.gr_gid or username in gr.gr_mem:
        return True
    if pw.pw_uid == os.geteuid():
        return gr.gr_gid in os.getgroups()
    return False


def is_user_trusted(username: str, trusted_users: list[str]) -> bool:
    for entry in trusted_users:
        if entry == "*" or entry == username:
            return True
        if entry.startswith("@") and user_in_group(username, entry[1:]):
            return True
    return False


def is_already_configured(etc_dir: Path, users: list[str]) -> tuple[bool, Path]:
    read_files, target_file = resolve_config_files(etc_dir)
    parsed = parse_system_nix_conf(read_files)

    subs = parsed["substituters"]
    tuna = SUBSTITUTERS[0]
    official = "https://cache.nixos.org"
    tuna_present = tuna in subs
    tuna_first = tuna_present and (
        official not in subs or subs.index(tuna) < subs.index(official)
    )
    keys_ok = all(k in parsed["trusted-public-keys"] for k in TRUSTED_PUBLIC_KEYS)
    users_ok = all(is_user_trusted(u, parsed["trusted-users"]) for u in users)

    return (tuna_first and keys_ok and users_ok), target_file


def render_managed_block(users: list[str]) -> str:
    unique_users = list(dict.fromkeys(u for u in users if u))
    lines = [
        BLOCK_START,
        f"substituters = {' '.join(SUBSTITUTERS)}",
        f"extra-trusted-public-keys = {' '.join(TRUSTED_PUBLIC_KEYS)}",
        f"extra-trusted-users = {' '.join(unique_users)}",
        BLOCK_END,
    ]
    return "\n".join(lines) + "\n"


def update_config_content(existing: str, users: list[str]) -> str:
    block = render_managed_block(users)
    pattern = re.compile(
        rf"^{re.escape(BLOCK_START)}\n.*?^{re.escape(BLOCK_END)}\n?",
        re.MULTILINE | re.DOTALL,
    )
    if pattern.search(existing):
        return pattern.sub(block, existing, count=1)

    if not existing:
        return block
    separator = (
        ""
        if existing.endswith("\n\n")
        else ("\n" if existing.endswith("\n") else "\n\n")
    )
    return existing + separator + block


def write_file_atomically(path: Path, content: str) -> None:
    path.parent.mkdir(parents=True, exist_ok=True)
    fd, tmp_path = tempfile.mkstemp(prefix=f".{path.name}.", dir=str(path.parent))
    try:
        with os.fdopen(fd, "w", encoding="utf-8") as handle:
            handle.write(content)
        os.chmod(tmp_path, 0o644)
        os.replace(tmp_path, path)
    except Exception:
        if os.path.exists(tmp_path):
            os.unlink(tmp_path)
        raise


def restart_nix_daemon() -> None:
    if sys.platform == "darwin":
        candidates = [
            (
                Path("/Library/LaunchDaemons/systems.determinate.nix-daemon.plist"),
                "system/systems.determinate.nix-daemon",
            ),
            (
                Path("/Library/LaunchDaemons/org.nixos.nix-daemon.plist"),
                "system/org.nixos.nix-daemon",
            ),
        ]
        for plist, service in candidates:
            if plist.exists():
                log_message(f"Restarting macOS nix-daemon ({service})...")
                subprocess.run(["launchctl", "kickstart", "-k", service], check=True)
                wait_for_daemon_socket()
                return
        log_message(
            "Could not locate nix-daemon LaunchDaemon plist to restart.", "warning"
        )
    elif sys.platform.startswith("linux"):
        if shutil.which("systemctl"):
            for service in ("determinate-nixd.service", "nix-daemon.service"):
                probe = subprocess.run(
                    ["systemctl", "cat", service],
                    stdout=subprocess.DEVNULL,
                    stderr=subprocess.DEVNULL,
                    check=False,
                )
                if probe.returncode == 0:
                    log_message(f"Restarting Linux {service}...")
                    subprocess.run(["systemctl", "restart", service], check=True)
                    wait_for_daemon_socket()
                    return
        log_message(
            "No systemd nix daemon service found; restart nix-daemon manually if needed.",
            "warning",
        )


def wait_for_daemon_socket(timeout: float = 5.0) -> None:
    deadline = time.monotonic() + timeout
    while time.monotonic() < deadline:
        if DAEMON_SOCKET.exists():
            time.sleep(0.2)
            return
        time.sleep(0.1)


def apply_config(etc_dir: Path, users: list[str], restart: bool = True) -> None:
    _, target_file = resolve_config_files(etc_dir)
    existing = target_file.read_text(encoding="utf-8") if target_file.is_file() else ""
    updated = update_config_content(existing, users)
    write_file_atomically(target_file, updated)
    log_message(
        f"Updated {target_file} with Tsinghua mirror and trusted-users ({', '.join(users)})."
    )
    if restart:
        restart_nix_daemon()


def main() -> int:
    parser = argparse.ArgumentParser(
        description="Ensure system /etc/nix config trusts the current user and prioritizes Tsinghua mirror."
    )
    parser.add_argument(
        "--apply",
        action="store_true",
        help="Write the system nix config directly (expects root privileges).",
    )
    parser.add_argument(
        "--user",
        action="append",
        dest="users",
        default=[],
        help="User(s) to ensure in extra-trusted-users.",
    )
    parser.add_argument(
        "--nix-etc-dir",
        type=Path,
        default=Path("/etc/nix"),
        help="Directory containing nix.conf (default: /etc/nix).",
    )
    parser.add_argument(
        "--no-restart",
        action="store_true",
        help="Do not restart nix-daemon after writing config (for testing).",
    )
    parser.add_argument(
        "--best-effort",
        action="store_true",
        help="Warn instead of failing if sudo is unavailable or rejected.",
    )
    args = parser.parse_args()

    if args.apply:
        users = args.users or [pwd.getpwuid(os.geteuid()).pw_name]
        apply_config(args.nix_etc_dir, users, restart=not args.no_restart)
        return 0

    # Single-user Nix has no nix-daemon trust boundary; --option accept-flake-config true is enough.
    if args.nix_etc_dir == Path("/etc/nix") and not DAEMON_SOCKET.exists():
        log_message(
            "Single-user Nix detected (no nix-daemon socket); skipping /etc/nix setup."
        )
        return 0

    # When running as root directly (e.g. on a router), nixConfig + --option accept-flake-config true
    # works immediately as long as `root` was not explicitly dropped from trusted-users.
    if os.geteuid() == 0:
        read_files, _ = resolve_config_files(args.nix_etc_dir)
        parsed = parse_system_nix_conf(read_files)
        if is_user_trusted("root", parsed["trusted-users"]):
            log_message(
                "Running as root (trusted by nix-daemon); skipping /etc/nix setup."
            )
            return 0
        apply_config(args.nix_etc_dir, ["root"], restart=not args.no_restart)
        return 0

    invoking_user = pwd.getpwuid(os.geteuid()).pw_name
    # Always require both `root` (used by `sudo darwin-rebuild`) and the invoking user to be trusted.
    users = list(
        dict.fromkeys(["root", *(args.users if args.users else [invoking_user])])
    )

    configured, target_file = is_already_configured(args.nix_etc_dir, users)
    if configured:
        log_message(f"Nix mirror & trusted-users already configured ({target_file}).")
        return 0

    log_message(
        f"System Nix config ({target_file}) is missing Tsinghua mirror or trusted-users for {', '.join(users)}."
    )

    if not shutil.which("sudo"):
        log_message(
            "sudo not found; cannot configure /etc/nix automatically. "
            "Nix may fall back to cache.nixos.org until trusted-users is configured.",
            "warning",
        )
        return 0 if args.best_effort else 1

    log_message(
        "Requesting one-time sudo to write Nix mirror config and restart nix-daemon..."
    )
    cmd = [
        "sudo",
        sys.executable,
        str(Path(__file__).resolve()),
        "--apply",
        "--nix-etc-dir",
        str(args.nix_etc_dir),
    ]
    if args.no_restart:
        cmd.append("--no-restart")
    for u in users:
        cmd.extend(["--user", u])

    try:
        result = subprocess.run(cmd, check=False)
    except KeyboardInterrupt:
        return 130

    if result.returncode != 0:
        if args.best_effort and result.returncode != 130:
            log_message(
                "Could not update /etc/nix via sudo; continuing anyway (may fall back to cache.nixos.org).",
                "warning",
            )
            return 0
        return result.returncode

    return 0


if __name__ == "__main__":
    sys.exit(main())
