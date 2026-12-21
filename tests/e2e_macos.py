#!/usr/bin/env python3
"""End-to-end interactive PTY verification for macOS dotfiles deployment.

Runs completely inside an isolated temporary HOME so it is safe to execute both
locally on a developer Mac (`make test-macos`) and in GitHub Actions (`macos-latest`).
"""

from __future__ import annotations

import argparse
import os
import shutil
import stat
import subprocess
import sys
import tempfile
import textwrap
import time
import tomllib
from pathlib import Path

from pty_driver import PromptRule, PtyError, PtySession

REPO_ROOT = Path(__file__).resolve().parent.parent
TEST_SUDO_PASS = "macos-e2e-pass"


def log(msg: str) -> None:
    print(f"[e2e-macos] {msg}", flush=True)


def write_executable(path: Path, content: str) -> None:
    path.write_text(textwrap.dedent(content).lstrip(), encoding="utf-8")
    path.chmod(0o755)


def copy_repo_snapshot(dst: Path) -> None:
    """Create a clean working-tree copy of the repo (no .git mutations)."""
    dst.mkdir(parents=True, exist_ok=True)
    for rel in (".chezmoiroot", "bootstrap.sh", "Makefile"):
        src_file = REPO_ROOT / rel
        if src_file.exists():
            shutil.copy2(src_file, dst / rel)

    def _ignore(_directory: str, names: list[str]) -> set[str]:
        return {n for n in names if n in {".git", ".DS_Store"}}

    shutil.copytree(REPO_ROOT / "home", dst / "home", symlinks=True, ignore=_ignore)
    shutil.copytree(REPO_ROOT / "config", dst / "config", symlinks=True, ignore=_ignore)


def setup_shims(
    shim_dir: Path,
    fake_home: Path,
    log_dir: Path,
    *,
    fast_mise: bool,
) -> None:
    """Create safe host-isolated shims for defaults, sudo, killall, and optionally mise."""
    shim_dir.mkdir(parents=True, exist_ok=True)
    log_dir.mkdir(parents=True, exist_ok=True)

    defaults_log = log_dir / "defaults.log"
    defaults_state = log_dir / "loginwindow.state"
    sudo_log = log_dir / "sudo.log"
    killall_log = log_dir / "killall.log"
    mise_log = log_dir / "mise.log"

    # Shim `defaults`: records writes, tracks loginwindow keys so configure_loginwindow
    # genuinely triggers sudo on first run and skips on subsequent runs.
    write_executable(
        shim_dir / "defaults",
        f"""\
        #!/usr/bin/env bash
        set -euo pipefail
        LOG="{defaults_log}"
        STATE="{defaults_state}"
        printf '%s\\n' "$*" >> "$LOG"
        if [[ "${{1:-}}" == "read" && "${{2:-}}" == "/Library/Preferences/com.apple.loginwindow" ]]; then
          key="${{3:-}}"
          if [[ -f "$STATE" ]]; then
            val="$(awk -v k="$key" '$1 == k {{ print $2 }}' "$STATE" | tail -n 1)"
            if [[ -n "$val" ]]; then
              printf '%s\\n' "$val"
              exit 0
            fi
          fi
          exit 1
        fi
        if [[ "${{1:-}}" == "write" && "${{2:-}}" == "/Library/Preferences/com.apple.loginwindow" ]]; then
          key="${{3:-}}"
          val="${{5:-}}"
          [[ "$val" == "false" ]] && val="0"
          [[ "$val" == "true" ]] && val="1"
          printf '%s %s\\n' "$key" "$val" >> "$STATE"
        fi
        exit 0
        """,
    )

    # Shim `sudo`: genuinely prompts on /dev/tty with echo disabled (just like macOS sudo),
    # verifying that chezmoi did not leave the PTY in raw mode, without touching host /etc.
    write_executable(
        shim_dir / "sudo",
        f"""\
        #!/usr/bin/env bash
        set -euo pipefail
        LOG="{sudo_log}"
        if [[ "${{1:-}}" == "-n" ]]; then
          exit 1
        fi
        if [[ ! -t 0 && ! -e /dev/tty ]]; then
          echo "sudo: a terminal is required to read the password" >&2
          exit 1
        fi
        printf 'Password:' > /dev/tty
        stty -echo < /dev/tty
        IFS= read -r pw < /dev/tty || true
        stty echo < /dev/tty
        printf '\\n' > /dev/tty
        if [[ "$pw" != "{TEST_SUDO_PASS}" ]]; then
          echo "Sorry, try again." >&2
          exit 1
        fi
        printf '%s\\n' "$*" >> "$LOG"
        case "${{1:-}}" in
          tee)
            cat >/dev/null
            exit 0
            ;;
          chmod)
            exit 0
            ;;
          defaults)
            exec "{shim_dir}/defaults" "${{@:2}}"
            ;;
          *)
            exec "$@"
            ;;
        esac
        """,
    )

    # Shim `killall` so the test never restarts the developer's Dock/Finder.
    write_executable(
        shim_dir / "killall",
        f"""\
        #!/usr/bin/env bash
        printf '%s\\n' "$*" >> "{killall_log}"
        exit 0
        """,
    )

    # Reuse host chezmoi binary in fake ~/.local/bin if present to avoid redundant download.
    local_bin = fake_home / ".local" / "bin"
    local_bin.mkdir(parents=True, exist_ok=True)
    host_chezmoi = shutil.which("chezmoi")
    if host_chezmoi:
        (local_bin / "chezmoi").symlink_to(host_chezmoi)

    host_mise = shutil.which("mise")
    if fast_mise:
        if not host_mise:
            raise RuntimeError("--fast-mise requires `mise` to already be installed on the host")
        # Populate fake ~/.local/share/mise/shims with read-only symlinks to the REAL
        # installed tool binaries (resolved via `mise which`, NOT host mise shims which
        # would trigger auto-installs inside $FAKE_HOME).
        fake_shims = fake_home / ".local" / "share" / "mise" / "shims"
        fake_shims.mkdir(parents=True, exist_ok=True)
        for tool in ("starship", "zoxide", "fzf", "atuin", "rg", "jq", "eza", "bat", "fd", "dust", "tmux", "nvim"):
            res = subprocess.run([host_mise, "which", tool], capture_output=True, text=True)
            candidate = res.stdout.strip() if res.returncode == 0 else (shutil.which(tool) or "")
            if candidate and Path(candidate).is_file() and not (fake_shims / tool).exists():
                (fake_shims / tool).symlink_to(candidate)

        # Clone host mise into a dedicated dir with basename `mise` (mise inspects argv[0])
        # and include that dir on PATH during exec so `mise activate zsh` does not emit
        # a double-quoted `export PATH="<host_dir>:$PATH"` line into cached mise.zsh.
        real_mise_dir = shim_dir.parent / "real-mise"
        real_mise_dir.mkdir(parents=True, exist_ok=True)
        mise_real = real_mise_dir / "mise"
        subprocess.run(["cp", "-c", host_mise, str(mise_real)], check=False)
        if not mise_real.exists():
            shutil.copy2(host_mise, mise_real)

        write_executable(
            local_bin / "mise",
            f"""\
            #!/usr/bin/env bash
            set -euo pipefail
            printf '%s\\n' "$*" >> "{mise_log}"
            case "${{1:-}}" in
              install|prune|reshim)
                exit 0
                ;;
              *)
                MISE_OFFLINE=1 PATH="$PATH:{real_mise_dir}" exec "{mise_real}" "$@"
                ;;
            esac
            """,
        )
    elif host_mise:
        (local_bin / "mise").symlink_to(host_mise)


def seed_legacy_nix_state(fake_home: Path, sandbox: Path) -> None:
    """Pre-populate legacy Nix symlinks & ~/.gitconfig to test 10-migrate-legacy.sh."""
    (fake_home / ".gitconfig").write_text("[user]\n\tname = Legacy\n", encoding="utf-8")

    legacy_store = sandbox / "legacy-nix-store"
    legacy_zsh = legacy_store / "zsh"
    legacy_zsh.mkdir(parents=True)
    (legacy_zsh / "API_KEYS").write_text("export E2E_API_KEY_LOADED=1\n", encoding="utf-8")
    (legacy_zsh / "local.zsh").write_text("export E2E_LOCAL_ZSH_LOADED=1\n", encoding="utf-8")
    (legacy_zsh / "nvim-secrets.env").write_text("SECRET=ok\n", encoding="utf-8")
    (legacy_store / "tmux").mkdir(parents=True)
    (legacy_store / "ssh").mkdir(parents=True)

    cfg = fake_home / ".config"
    cfg.mkdir(parents=True, exist_ok=True)
    (cfg / "zsh").symlink_to(legacy_zsh)
    (cfg / "tmux").symlink_to(legacy_store / "tmux")
    (cfg / "ssh").symlink_to(legacy_store / "ssh")

    legacy_hist_dir = cfg / "zsh-nix"
    legacy_hist_dir.mkdir(parents=True)
    (legacy_hist_dir / ".zsh_history").write_text(": 1700000000:0;echo legacy-history\n", encoding="utf-8")


def build_sandbox_env(fake_home: Path, shim_dir: Path, real_mise: bool) -> dict[str, str]:
    """Build clean environment isolated to fake_home, stripping any DOTFILES_* overrides."""
    base_path_parts = [
        str(shim_dir),
        str(fake_home / ".local" / "bin"),
        str(fake_home / ".local" / "share" / "mise" / "shims"),
        "/opt/homebrew/bin",
        "/usr/local/bin",
        "/usr/bin",
        "/bin",
        "/usr/sbin",
        "/sbin",
    ]
    env = {
        "HOME": str(fake_home),
        "USER": os.environ.get("USER", "tester"),
        "LOGNAME": os.environ.get("LOGNAME", "tester"),
        "SHELL": "/bin/zsh",
        "TERM": "xterm-256color",
        "LANG": "en_US.UTF-8",
        "PATH": ":".join(base_path_parts),
        "XDG_CONFIG_HOME": str(fake_home / ".config"),
        "XDG_DATA_HOME": str(fake_home / ".local" / "share"),
        "XDG_CACHE_HOME": str(fake_home / ".cache"),
        "XDG_STATE_HOME": str(fake_home / ".local" / "state"),
    }
    # Pass through GitHub token & proxies if set (prevents GitHub API rate limiting in CI).
    for key in (
        "GITHUB_TOKEN",
        "MISE_GITHUB_TOKEN",
        "http_proxy",
        "https_proxy",
        "all_proxy",
        "no_proxy",
        "HTTP_PROXY",
        "HTTPS_PROXY",
        "ALL_PROXY",
        "NO_PROXY",
    ):
        if os.environ.get(key):
            env[key] = os.environ[key]
    if real_mise:
        env.setdefault("MISE_YES", "1")
    return env


def verify_brewfile(repo_copy: Path, fake_home: Path, env: dict[str, str]) -> None:
    """Validate Brewfile.tmpl syntax and 20-brew-bundle.sh.tmpl script logic safely."""
    log("Validating Brewfile.tmpl and 20-brew-bundle.sh.tmpl...")
    cfg = fake_home / ".config" / "chezmoi" / "chezmoi.toml"
    brewfile = subprocess.check_output(
        [
            "chezmoi",
            "execute-template",
            "--config",
            str(cfg),
            "--source",
            str(repo_copy),
            "--override-data",
            '{"macos_brew":true}',
        ],
        input=(repo_copy / "home" / "dot_config" / "Brewfile.tmpl").read_text(encoding="utf-8"),
        text=True,
        env=env,
    )
    assert 'brew "gnu-sed"' in brewfile, "Expected gnu-sed in rendered Brewfile"
    assert 'cask "ghostty"' in brewfile, "Expected ghostty cask in rendered Brewfile"

    # Evaluate Brewfile DSL using macOS system ruby with stubbed tap/brew/cask methods.
    if shutil.which("ruby"):
        dsl_check = textwrap.dedent(
            """\
            $taps = 0; $brews = 0; $casks = 0
            def tap(*); $taps += 1; end
            def brew(*); $brews += 1; end
            def cask(*); $casks += 1; end
            eval(STDIN.read, binding, "Brewfile")
            raise "empty Brewfile" if $taps == 0 || $brews == 0 || $casks == 0
            puts "Brewfile DSL OK: taps=#{$taps} brews=#{$brews} casks=#{$casks}"
            """
        )
        out = subprocess.check_output(["ruby", "-e", dsl_check], input=brewfile, text=True)
        log(out.strip())

    brew_script = subprocess.check_output(
        [
            "chezmoi",
            "execute-template",
            "--config",
            str(cfg),
            "--source",
            str(repo_copy),
            "--override-data",
            '{"macos_brew":true}',
        ],
        input=(repo_copy / "home" / ".chezmoiscripts" / "run_onchange_after_20-brew-bundle.sh.tmpl").read_text(
            encoding="utf-8"
        ),
        text=True,
        env=env,
    )
    subprocess.run(["/bin/bash", "-n"], input=brew_script, text=True, check=True)
    assert "--no-upgrade" in brew_script, "20-brew-bundle.sh must pass --no-upgrade"
    assert "brew bundle cleanup" in brew_script, "20-brew-bundle.sh must run brew bundle cleanup"


def verify_zsh_runtime(repo_copy: Path, fake_home: Path, env: dict[str, str]) -> None:
    """Verify both non-ZLE `zsh -i -c` and real interactive PTY `zsh -i` (ZLE enabled)."""
    log("Verifying non-ZLE interactive Zsh (`zsh -i -c`)...")
    res = subprocess.run(
        [
            "/bin/zsh",
            "-i",
            "-c",
            'print -r -- "EDITOR=$EDITOR|ZDOTDIR=$ZDOTDIR|API=$E2E_API_KEY_LOADED|LOCAL=$E2E_LOCAL_ZSH_LOADED|PATH=$PATH"',
        ],
        stdin=subprocess.DEVNULL,
        capture_output=True,
        text=True,
        env=env,
        timeout=30,
        start_new_session=True,
    )
    assert res.returncode == 0, f"zsh -i -c failed (rc={res.returncode}): stderr={res.stderr}"
    assert res.stderr.strip() == "", f"Unexpected stderr from zsh -i -c:\n{res.stderr}"
    assert "Welcome, Human." in res.stdout, f"custom.zsh banner missing:\n{res.stdout}"
    assert "EDITOR=nvim" in res.stdout, f"EDITOR mismatch:\n{res.stdout}"
    assert f"ZDOTDIR={fake_home}/.config/zsh" in res.stdout, f"ZDOTDIR mismatch:\n{res.stdout}"
    assert "API=1|LOCAL=1" in res.stdout, f"Migrated API_KEYS/local.zsh not loaded:\n{res.stdout}"
    path_line = [line for line in res.stdout.splitlines() if "PATH=" in line][-1]
    path_val = path_line.split("PATH=", 1)[1]
    assert path_val.startswith(f"{fake_home}/.local/bin:{fake_home}/.local/share/mise/shims:"), (
        f"~/.local/bin and mise/shims must be first in PATH, got: {path_val}"
    )

    log("Verifying real interactive PTY Zsh (ZLE + plugins + prompt)...")
    with PtySession(["/bin/zsh", "-i"], cwd=str(fake_home), env=env) as sess:
        sess.expect(r"Welcome, Human\.", timeout=20)
        # Allow prompt to finish rendering before issuing commands.
        time.sleep(0.4)
        sess.sendline('print -r -- "__E2E_ZLE__=$options[zle]|$(alias vim 2>/dev/null || echo noalias)"')
        sess.expect(r"__E2E_ZLE__=on\|", timeout=15)
        sess.sendline("exit")
        rc = sess.drive([], timeout=15, check_final_tty=True)
        assert rc == 0, f"Interactive Zsh exited with rc={rc}\n{sess.clean_transcript}"
        bad_markers = (
            "command not found",
            "no such widget",
            "can only be called from widget",
            "parse error",
            "zsh: insecure directories",
        )
        for marker in bad_markers:
            assert marker not in sess.clean_transcript, (
                f"Detected Zsh error '{marker}' in interactive PTY session:\n{sess.clean_transcript}"
            )

    # Verify starship.toml symlink mtime cache invalidation (regression test for 0f60839).
    starship_cache = fake_home / ".cache" / "zsh" / "init" / "starship.zsh"
    starship_src = repo_copy / "config" / "starship" / "starship.toml"
    if starship_cache.exists() and starship_src.exists():
        log("Verifying starship.toml symlink mtime cache invalidation...")
        old_mtime = starship_cache.stat().st_mtime
        future = time.time() + 10
        os.utime(starship_src, (future, future))
        # Set cache mtime slightly in the past so comparison is deterministic even on coarse FS.
        os.utime(starship_cache, (old_mtime - 5, old_mtime - 5))
        before = starship_cache.stat().st_mtime
        subprocess.run(["/bin/zsh", "-i", "-c", "exit"], env=env, check=True, timeout=30)
        after = starship_cache.stat().st_mtime
        assert after > before, (
            f"starship.zsh cache was not refreshed after updating symlink target (before={before}, after={after})"
        )


def main() -> int:
    parser = argparse.ArgumentParser(description="Interactive PTY E2E verification for macOS dotfiles")
    mode = parser.add_mutually_exclusive_group()
    mode.add_argument(
        "--fast-mise",
        action="store_true",
        default=True,
        help="Shim heavy mise install/prune/reshim using host binaries (default, ~15s)",
    )
    mode.add_argument(
        "--real-mise",
        action="store_true",
        help="Run real mise install/prune/reshim end-to-end (recommended in CI)",
    )
    parser.add_argument("--keep-sandbox", action="store_true", help="Do not delete temp sandbox on exit")
    args = parser.parse_args()
    fast_mise = not args.real_mise

    sandbox = Path(tempfile.mkdtemp(prefix="dotfiles-e2e-macos-"))
    log(f"Sandbox: {sandbox} (mode={'real-mise' if args.real_mise else 'fast-mise'})")

    try:
        repo_copy = sandbox / "dotfiles"
        fake_home = sandbox / "home"
        shim_dir = sandbox / "shims"
        log_dir = sandbox / "logs"
        fake_home.mkdir()

        copy_repo_snapshot(repo_copy)
        setup_shims(shim_dir, fake_home, log_dir, fast_mise=fast_mise)
        seed_legacy_nix_state(fake_home, sandbox)
        env = build_sandbox_env(fake_home, shim_dir, real_mise=args.real_mise)

        # 1. Drive real `/bin/bash bootstrap.sh` (macOS Bash 3.2!) interactively via PTY.
        # Note: chezmoi v2.75+ uses Bubbletea TUI (raw mode) during its own init prompts,
        # then restores cooked mode before running run_* scripts. Checking cooked mode on
        # `sudo_password` and on final exit specifically catches raw-TTY leaks (321d1dc).
        log("Step 1/6: Running interactive `/bin/bash bootstrap.sh` in real PTY (Bash 3.2)...")
        rules = [
            PromptRule.compile(
                "profile",
                r"Select machine profile\?[^\n]*\n>\s*",
                "w",  # chezmoi promptChoiceOnce auto-submits on unambiguous prefix
            ),
            PromptRule.compile(
                "use_mirrors",
                r"Use China mirrors[^\n]*\?[^\n]*\n>\s*",
                "n",  # chezmoi promptBoolOnce auto-submits on y/n
            ),
            PromptRule.compile(
                "git_name",
                r"Git user\.name\?[^\n]*\n>\s*",
                "E2E Test User\r",
            ),
            PromptRule.compile(
                "git_email",
                r"Git user\.email\?[^\n]*\n>\s*",
                "e2e@example.com\r",
            ),
            PromptRule.compile(
                "macos_defaults",
                r"Apply macOS system defaults[^\n]*\?[^\n]*\n>\s*",
                "y",
            ),
            PromptRule.compile(
                "macos_brew",
                r"Manage macOS packages via Homebrew Brewfile\?[^\n]*\n>\s*",
                "n",
            ),
            PromptRule.compile(
                "sudo_password",
                r"Password:\s*",
                TEST_SUDO_PASS + "\r",
                max_matches=5,
                required=True,
                check_cooked=True,
                allow_noecho=True,
            ),
        ]

        with PtySession(["/bin/bash", str(repo_copy / "bootstrap.sh")], cwd=str(repo_copy), env=env) as sess:
            rc = sess.drive(rules, timeout=900 if args.real_mise else 120)
            if rc != 0:
                raise PtyError(f"bootstrap.sh exited with rc={rc}\n{sess.clean_transcript}")

        log("Interactive bootstrap.sh completed cleanly with all 6 prompts + TTY sudo verified.")

        # 2. Verify generated chezmoi config, files, permissions, and legacy migration.
        log("Step 2/6: Verifying rendered configs, permissions, and legacy Nix migration...")
        chezmoi_toml = fake_home / ".config" / "chezmoi" / "chezmoi.toml"
        parsed = tomllib.loads(chezmoi_toml.read_text(encoding="utf-8"))
        assert parsed.get("progress") is False, f"progress must be false in chezmoi.toml: {parsed}"
        data = parsed["data"]
        assert data["profile"] == "workstation", data
        assert data["use_mirrors"] is False, data
        assert data["git_name"] == "E2E Test User", data
        assert data["git_email"] == "e2e@example.com", data
        assert data["macos_defaults"] is True, data
        assert data["macos_brew"] is False, data

        assert not (fake_home / ".gitconfig").exists(), "Legacy ~/.gitconfig should be removed"
        git_cfg = (fake_home / ".config" / "git" / "config").read_text(encoding="utf-8")
        assert "name = E2E Test User" in git_cfg and "gpgsign = true" in git_cfg, git_cfg

        ssh_dir_mode = stat.S_IMODE((fake_home / ".ssh").stat().st_mode)
        ssh_cfg_mode = stat.S_IMODE((fake_home / ".ssh" / "config").stat().st_mode)
        assert ssh_dir_mode == 0o700, f"~/.ssh mode expected 0700, got {oct(ssh_dir_mode)}"
        assert ssh_cfg_mode == 0o600, f"~/.ssh/config mode expected 0600, got {oct(ssh_cfg_mode)}"

        zsh_dir = fake_home / ".config" / "zsh"
        assert zsh_dir.is_dir() and not zsh_dir.is_symlink(), "~/.config/zsh must be a real dir"
        for preserved in ("API_KEYS", "local.zsh", "nvim-secrets.env", ".zsh_history"):
            assert (zsh_dir / preserved).is_file(), f"Expected migrated/preserved file: {preserved}"
        assert "legacy-history" in (zsh_dir / ".zsh_history").read_text(encoding="utf-8")
        assert (fake_home / ".config" / "tmux").is_dir() and not (fake_home / ".config" / "tmux").is_symlink()
        assert (fake_home / ".config" / "ssh").is_dir() and not (fake_home / ".config" / "ssh").is_symlink()

        assert (zsh_dir / "custom.zsh").is_symlink(), "custom.zsh should be a hot-edit symlink"
        assert (fake_home / ".config" / "starship.toml").is_symlink(), "starship.toml should be a symlink"

        # Verify 10-macos-defaults.sh ran both user defaults AND sudo loginwindow (regression 4ebf6d9).
        defaults_log_text = (log_dir / "defaults.log").read_text(encoding="utf-8")
        sudo_log_text = (log_dir / "sudo.log").read_text(encoding="utf-8")
        assert "write com.apple.dock autohide -bool true" in defaults_log_text, defaults_log_text
        assert "defaults write /Library/Preferences/com.apple.loginwindow GuestEnabled -bool false" in sudo_log_text, (
            sudo_log_text
        )
        assert "defaults write /Library/Preferences/com.apple.loginwindow SHOWFULLNAME -bool true" in sudo_log_text, (
            sudo_log_text
        )

        # Verify Zsh externals & pre-compiled .zwc caches exist.
        plugins_dir = fake_home / ".local" / "share" / "zsh" / "plugins"
        for plugin in ("fzf-tab", "zsh-autosuggestions", "zsh-syntax-highlighting", "zsh-history-substring-search"):
            assert (plugins_dir / plugin).is_dir(), f"Missing chezmoi external plugin: {plugin}"
        init_cache = fake_home / ".cache" / "zsh" / "init"
        assert (init_cache / "mise.zsh").is_file() and (init_cache / "mise.zsh.zwc").is_file()

        # 3. Verify idempotency: second `chezmoi diff` MUST be empty (catches .zwc drift 76faf69).
        log("Step 3/6: Verifying second-run idempotency (`chezmoi diff` + `chezmoi apply`)...")
        diff_res = subprocess.run(
            ["chezmoi", "diff"],
            capture_output=True,
            text=True,
            env=env,
            check=True,
        )
        assert diff_res.stdout.strip() == "", f"Expected empty `chezmoi diff` after apply, got:\n{diff_res.stdout}"
        subprocess.run(["chezmoi", "apply", "--progress=false"], env=env, check=True)

        # 4. Verify refresh-zsh-cache single targets (regression cb5be5c).
        log("Step 4/6: Verifying refresh-zsh-cache single targets...")
        for target in ("mise", "starship", "zoxide", "fzf", "atuin"):
            subprocess.run([str(fake_home / ".local" / "bin" / "refresh-zsh-cache"), target], env=env, check=True)

        # 5. Verify Brewfile.tmpl & 20-brew-bundle.sh.tmpl.
        log("Step 5/6: Verifying Brewfile DSL & brew-bundle script...")
        verify_brewfile(repo_copy, fake_home, env)

        # 6. Verify real Zsh runtime (non-ZLE & PTY ZLE + starship mtime invalidation).
        log("Step 6/6: Verifying Zsh runtime (non-ZLE + interactive PTY)...")
        verify_zsh_runtime(repo_copy, fake_home, env)

        log("ALL macOS E2E CHECKS PASSED!")
        return 0
    finally:
        if args.keep_sandbox:
            log(f"Keeping sandbox at: {sandbox}")
        else:
            shutil.rmtree(sandbox, ignore_errors=True)


if __name__ == "__main__":
    sys.exit(main())
