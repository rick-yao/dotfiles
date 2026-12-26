#!/usr/bin/env python3
"""In-container end-to-end interactive PTY verification for Linux dotfiles deployment.

Intended to run as root inside an ephemeral Linux container (Ubuntu/Debian) via
tests/run-linux-docker.sh (used by GitHub Actions CI or local Docker).
Creates a real non-root user `tester` with password-protected sudo (NO NOPASSWD)
so both `chezmoi init` prompts AND real `/dev/tty` `sudo` password prompts are
genuinely exercised and verified.
"""

from __future__ import annotations

import argparse
import os
import pwd
import shutil
import stat
import subprocess
import sys
import time
import tomllib
from pathlib import Path

from e2e_common import (
    ZSH_ERROR_MARKERS,
    apply_passthrough_env,
    assert_home_prepared,
    chezmoi_base_prompt_rules,
    copy_repo_snapshot,
    extract_probe_path,
    seed_local_overrides,
    sudo_password_rule,
)
from pty_driver import PromptRule, PtyError, PtySession

TEST_USER = "tester"
TEST_PASS = "linux-e2e-pass"
SUDO_PROMPT_RE = rf"\[sudo\] password for {TEST_USER}:\s*"


def log(msg: str) -> None:
    print(f"[e2e-linux] {msg}", flush=True)


def run(cmd: list[str], **kwargs: object) -> subprocess.CompletedProcess[str]:
    return subprocess.run(cmd, text=True, check=True, **kwargs)  # type: ignore[arg-type]


def setup_test_user() -> pwd.struct_passwd:
    """Create non-root user `tester` with password-required sudo (explicitly NO NOPASSWD)."""
    try:
        pw = pwd.getpwnam(TEST_USER)
    except KeyError:
        run(["useradd", "-m", "-s", "/bin/bash", "-G", "sudo", TEST_USER])
        pw = pwd.getpwnam(TEST_USER)

    subprocess.run(["chpasswd"], input=f"{TEST_USER}:{TEST_PASS}\n", text=True, check=True)

    # Preserve GITHUB_TOKEN across sudo -H so CI does not hit GitHub's 60/hr IP rate limit,
    # while keeping full password authentication required on /dev/tty.
    sudoers_file = Path("/etc/sudoers.d/90-dotfiles-e2e")
    sudoers_file.write_text(
        'Defaults env_keep += "GITHUB_TOKEN MISE_GITHUB_TOKEN"\n'
        f"{TEST_USER} ALL=(ALL:ALL) ALL\n",
        encoding="utf-8",
    )
    sudoers_file.chmod(0o440)
    run(["visudo", "-cf", str(sudoers_file)])
    return pw


def prepare_repo_for_user(src_repo: Path, dst_repo: Path, pw: pwd.struct_passwd) -> Path:
    """Copy repo into /home/tester/dotfiles with a local bare git origin and untracked secrets."""
    copy_repo_snapshot(src_repo, dst_repo, include_gitignore=True)

    bare_origin = Path("/tmp/dotfiles-origin.git")
    if bare_origin.exists():
        shutil.rmtree(bare_origin)
    run(["git", "init", "--bare", "-b", "main", str(bare_origin)])
    git_env = {
        **os.environ,
        "GIT_AUTHOR_NAME": "E2E Seed",
        "GIT_AUTHOR_EMAIL": "seed@example.com",
        "GIT_COMMITTER_NAME": "E2E Seed",
        "GIT_COMMITTER_EMAIL": "seed@example.com",
    }
    run(["git", "-C", str(dst_repo), "init", "-b", "main"], env=git_env)
    run(["git", "-C", str(dst_repo), "add", "-A"], env=git_env)
    run(["git", "-C", str(dst_repo), "commit", "-q", "-m", "seed"], env=git_env)
    run(["git", "-C", str(dst_repo), "remote", "add", "origin", str(bare_origin)], env=git_env)
    run(["git", "-C", str(dst_repo), "push", "-q", "-u", "origin", "main"], env=git_env)

    # Pre-seed untracked local secrets inside the repo working tree (regression test for 875a616:
    # these MUST be excluded when staging /root/.local/share/chezmoi).
    zsh_cfg = dst_repo / "config" / "zsh"
    (zsh_cfg / "API_KEYS").write_text("export SECRET_REPO_KEY=do-not-leak-to-root\n", encoding="utf-8")
    (zsh_cfg / "local.zsh").write_text("export SECRET_LOCAL_ZSH=do-not-leak-to-root\n", encoding="utf-8")
    (zsh_cfg / "nvim-secrets.env").write_text("NVIM_SECRET=do-not-leak-to-root\n", encoding="utf-8")

    run(["chown", "-R", f"{pw.pw_uid}:{pw.pw_gid}", str(dst_repo), str(bare_origin)])
    return bare_origin


def user_env(pw: pwd.struct_passwd, *, extra: dict[str, str] | None = None) -> dict[str, str]:
    home = pw.pw_dir
    env = apply_passthrough_env(
        {
            "HOME": home,
            "USER": pw.pw_name,
            "LOGNAME": pw.pw_name,
            "SHELL": "/bin/bash",
            "TERM": "xterm-256color",
            "LANG": "C.UTF-8",
            "PATH": f"{home}/.local/bin:{home}/.local/share/mise/shims:/usr/local/sbin:/usr/local/bin:/usr/sbin:/usr/bin:/sbin:/bin",
        }
    )
    if extra:
        env.update(extra)
    return env


def run_as_user(
    pw: pwd.struct_passwd,
    cmd: list[str],
    *,
    cwd: str,
    env: dict[str, str],
    timeout: int = 120,
    detach_tty: bool = False,
) -> subprocess.CompletedProcess[str]:
    def _drop_privs() -> None:
        if detach_tty:
            os.setsid()
        os.initgroups(pw.pw_name, pw.pw_gid)
        os.setgid(pw.pw_gid)
        os.setuid(pw.pw_uid)

    return subprocess.run(
        cmd,
        cwd=cwd,
        env=env,
        stdin=subprocess.DEVNULL,
        capture_output=True,
        text=True,
        timeout=timeout,
        preexec_fn=_drop_privs,
    )


def assert_chezmoi_idempotent(pw: pwd.struct_passwd, cwd: str, env: dict[str, str]) -> None:
    """Assert second-run `chezmoi diff` is empty (catches .zwc drift 76faf69) and apply succeeds."""
    diff_res = run_as_user(pw, ["chezmoi", "diff"], cwd=cwd, env=env, timeout=60)
    assert diff_res.returncode == 0, diff_res.stderr
    assert diff_res.stdout.strip() == "", f"Expected empty `{pw.pw_name}` chezmoi diff, got:\n{diff_res.stdout}"
    apply_res = run_as_user(pw, ["chezmoi", "apply", "--progress=false"], cwd=cwd, env=env, timeout=120)
    assert apply_res.returncode == 0, apply_res.stderr


def inject_hostile_etc_zshrc() -> None:
    """Append a PATH-clobbering line to /etc/zsh/zshrc to verify dot_zshrc.tmpl keeps precedence (78774d3, 7db8719)."""
    etc_zshrc = Path("/etc/zsh/zshrc")
    etc_zshrc.parent.mkdir(parents=True, exist_ok=True)
    marker = "# e2e-path-clobber"
    existing = etc_zshrc.read_text(encoding="utf-8") if etc_zshrc.exists() else ""
    if marker not in existing:
        with etc_zshrc.open("a", encoding="utf-8") as f:
            f.write(f"\n{marker}\nPATH=/usr/local/bin:/usr/bin:/bin:$PATH\n")


def assert_root_snapshot_security() -> None:
    """Verify /root/.local/share/chezmoi ownership, permissions, and absence of user secrets (875a616)."""
    root_src = Path("/root/.local/share/chezmoi")
    assert root_src.is_dir(), f"Expected root snapshot at {root_src}"

    for forbidden in (
        "config/zsh/API_KEYS",
        "config/zsh/local.zsh",
        "config/zsh/nvim-secrets.env",
        "config/nvim",
        "config/tmux/tmux_plugin",
    ):
        assert not (root_src / forbidden).exists(), f"Forbidden path leaked into root snapshot: {forbidden}"

    for dirpath, dirnames, filenames in os.walk(root_src):
        for name in [*dirnames, *filenames]:
            p = Path(dirpath) / name
            st = p.lstat()
            assert st.st_uid == 0 and st.st_gid == 0, f"Non-root ownership on {p}: {st.st_uid}:{st.st_gid}"
            if not stat.S_ISLNK(st.st_mode):
                assert (stat.S_IMODE(st.st_mode) & 0o022) == 0, (
                    f"Group/world writable file in root snapshot: {p} ({oct(stat.S_IMODE(st.st_mode))})"
                )


def verify_zsh_for_account(
    pw: pwd.struct_passwd,
    *,
    expected_editor: str,
    expected_path_prefix: str,
    expect_libva_ihd: bool,
    expect_vim_alias_nvim: bool,
    expect_nvim: bool,
    expect_migrated_env: bool = False,
) -> None:
    """Verify both headless non-TTY `zsh -i -c` and real PTY `zsh -i` for a Linux user or root."""
    label = pw.pw_name
    env = user_env(pw, extra={"SHELL": "/usr/bin/zsh"})
    log(f"Verifying headless non-TTY `zsh -i -c` for {label}...")
    probe = (
        'print -r -- "EDITOR=$EDITOR|LIBVA=${LIBVA_DRIVER_NAME:-}|API=${E2E_API_KEY_LOADED:-}|'
        'LOCAL=${E2E_LOCAL_ZSH_LOADED:-}|VIM_ALIAS=$(alias vim 2>/dev/null || echo none)|PATH=$PATH"'
    )
    res = run_as_user(pw, ["zsh", "-i", "-c", probe], cwd=pw.pw_dir, env=env, timeout=30, detach_tty=True)
    assert res.returncode == 0, f"{label} zsh -i -c failed (rc={res.returncode}):\nstderr={res.stderr}\nstdout={res.stdout}"
    assert res.stderr.strip() == "", f"Unexpected stderr from {label} zsh -i -c:\n{res.stderr}"
    assert "Welcome, Human." in res.stdout, f"{label} custom.zsh banner missing:\n{res.stdout}"
    assert f"EDITOR={expected_editor}|" in res.stdout, f"{label} EDITOR mismatch:\n{res.stdout}"
    if expect_libva_ihd:
        assert "LIBVA=iHD|" in res.stdout, f"{label} expected LIBVA_DRIVER_NAME=iHD:\n{res.stdout}"
    if expect_migrated_env:
        assert "API=1|LOCAL=1|" in res.stdout, f"{label} migrated API_KEYS/local.zsh missing:\n{res.stdout}"
    if expect_vim_alias_nvim:
        assert "VIM_ALIAS=vim=nvim|" in res.stdout, f"{label} expected alias vim=nvim:\n{res.stdout}"
    else:
        assert "VIM_ALIAS=none|" in res.stdout, f"{label} should NOT alias vim=nvim:\n{res.stdout}"

    path_val = extract_probe_path(res.stdout)
    assert path_val.startswith(expected_path_prefix), (
        f"{label} PATH must start with {expected_path_prefix!r} (even after /etc/zsh/zshrc!), got: {path_val}"
    )

    log(f"Verifying interactive PTY `zsh -i` (ZLE + plugins + tools) for {label}...")
    with PtySession(
        ["zsh", "-i"],
        cwd=pw.pw_dir,
        env=env,
        uid=pw.pw_uid,
        gid=pw.pw_gid,
        username=pw.pw_name,
    ) as sess:
        sess.expect(r"Welcome, Human\.", timeout=20)
        time.sleep(0.4)
        sess.sendline(
            'print -r -- "__E2E__=zle:$options[zle]|rg:$(command -v rg || echo missing)|vim:$(command -v vim || echo missing)|nvim:$(command -v nvim || echo missing)"'
        )
        m = sess.expect(r"__E2E__=zle:on\|[^\n]+", timeout=15)
        summary = m.group(0)
        log(f"  {label} PTY probe: {summary}")
        assert "|rg:missing" not in summary, f"{label} missing rg in interactive zsh: {summary}"
        assert "|vim:missing" not in summary, f"{label} missing vim in interactive zsh: {summary}"
        if expect_nvim:
            assert "|nvim:missing" not in summary, f"{label} missing nvim in interactive zsh: {summary}"
        else:
            assert "|nvim:missing" in summary, f"{label} must NOT have nvim installed: {summary}"
        sess.sendline("exit")
        rc = sess.drive([], timeout=15, check_final_tty=True)
        assert rc == 0, f"{label} interactive zsh exited with rc={rc}\n{sess.clean_transcript}"
        for bad in ZSH_ERROR_MARKERS:
            assert bad not in sess.clean_transcript, f"{label} interactive zsh error '{bad}':\n{sess.clean_transcript}"


def verify_root_account(repo_dir: Path) -> None:
    """Verify root router deployment, mise /home isolation, idempotency, and Zsh runtime."""
    log("Verifying root router profile, mise /home isolation, and idempotency...")
    root_pw = pwd.getpwnam("root")
    root_env = user_env(root_pw)

    root_toml = tomllib.loads(Path("/root/.config/chezmoi/chezmoi.toml").read_text(encoding="utf-8"))
    assert root_toml.get("progress") is False, root_toml
    assert root_toml["data"]["profile"] == "router", root_toml
    assert root_toml["data"]["linux_root_router"] is False, root_toml

    assert_root_snapshot_security()

    root_mise_cfg = Path("/root/.config/mise/config.toml").read_text(encoding="utf-8")
    assert 'ignored_config_paths = ["/home"]' in root_mise_cfg, root_mise_cfg
    assert "neovim" not in root_mise_cfg, "root mise config must skip neovim (f1ba43f)"
    assert not Path("/root/.config/nvim").exists() and not Path("/root/.config/nvim").is_symlink()
    assert Path("/root/.vimrc").is_symlink(), "root must have ~/.vimrc symlink"

    # Place a marker mise.toml inside /home/tester/dotfiles and confirm root's zsh env
    # (MISE_IGNORED_CONFIG_PATHS=/home from ~/.zshenv) ignores all /home mise configs.
    marker_mise = repo_dir / "mise.toml"
    marker_mise.write_text('[env]\nLEAKED_FROM_HOME_MISE = "1"\n', encoding="utf-8")
    try:
        cfg_res = run_as_user(root_pw, ["zsh", "-c", "mise config"], cwd=str(repo_dir), env=root_env, timeout=30)
        assert cfg_res.returncode == 0, f"root mise config failed: {cfg_res.stderr}"
        assert "/home/" not in cfg_res.stdout, (
            f"root mise loaded a config under /home despite MISE_IGNORED_CONFIG_PATHS!:\n{cfg_res.stdout}"
        )
    finally:
        marker_mise.unlink(missing_ok=True)

    assert_chezmoi_idempotent(root_pw, "/root", root_env)

    verify_zsh_for_account(
        root_pw,
        expected_editor="vim",
        expected_path_prefix="/root/.local/bin:/root/.local/share/mise/shims:",
        expect_libva_ihd=False,
        expect_vim_alias_nvim=False,
        expect_nvim=False,
    )


def drive_pty_command(
    pw: pwd.struct_passwd,
    cmd: list[str],
    *,
    cwd: Path,
    env: dict[str, str],
    rules: list[PromptRule],
    timeout: float,
) -> str:
    """Run a command inside a real PTY owned by `pw`, assert rc == 0, and return clean transcript."""
    with PtySession(
        cmd,
        cwd=str(cwd),
        env=env,
        uid=pw.pw_uid,
        gid=pw.pw_gid,
        username=pw.pw_name,
    ) as sess:
        rc = sess.drive(rules, timeout=timeout)
        if rc != 0:
            raise PtyError(f"{cmd} exited with rc={rc}\n{sess.clean_transcript[-8000:]}")
        return sess.clean_transcript


def run_workstation_jellyfin(src_repo: Path) -> None:
    log("=== Scenario: workstation-jellyfin (Ubuntu interactive PTY + password sudo + root router) ===")
    pw = setup_test_user()
    user_home = Path(pw.pw_dir)
    repo_dir = user_home / "dotfiles"
    prepare_repo_for_user(src_repo, repo_dir, pw)
    seed_local_overrides(user_home)
    run(["chown", "-R", f"{pw.pw_uid}:{pw.pw_gid}", str(user_home)])
    env = user_env(pw)

    log("Step 1/5: Driving interactive `./bootstrap.sh` as tester in real PTY...")
    rules = [
        *chezmoi_base_prompt_rules(
            profile_key="w",
            mirrors_key="n",
            git_name="Linux E2E",
            git_email="linux-e2e@example.com",
        ),
        PromptRule.compile("linux_ffmpeg", r"Linux FFmpeg provider\?[^\n]*\n>\s*", "j"),
        PromptRule.compile("linux_root_router", r"Also install router profile for root[^\n]*\?[^\n]*\n>\s*", "y"),
        sudo_password_rule(SUDO_PROMPT_RE, TEST_PASS, max_matches=6),
    ]
    drive_pty_command(pw, ["bash", str(repo_dir / "bootstrap.sh")], cwd=repo_dir, env=env, rules=rules, timeout=900)

    log("Step 2/5: Verifying tester config, local overrides, jellyfin-ffmpeg, and idempotency...")
    parsed = tomllib.loads((user_home / ".config" / "chezmoi" / "chezmoi.toml").read_text(encoding="utf-8"))
    assert parsed.get("progress") is False, parsed
    data = parsed["data"]
    assert data["profile"] == "workstation", data
    assert data["use_mirrors"] is False, data
    assert data["linux_ffmpeg"] == "jellyfin", data
    assert data["linux_root_router"] is True, data

    assert_home_prepared(user_home)

    # Verify real apt packages: jellyfin-ffmpeg7 + vainfo + vim + zsh (7c67edc, 2c308ed).
    ff_res = run(["/usr/lib/jellyfin-ffmpeg/ffmpeg", "-version"], capture_output=True)
    assert "ffmpeg version" in ff_res.stdout, ff_res.stdout
    assert shutil.which("vainfo"), "vainfo must be installed for jellyfin-ffmpeg"
    assert shutil.which("vim"), "vim must be installed in base Linux packages"
    assert shutil.which("zsh"), "zsh must be installed in base Linux packages"

    assert_chezmoi_idempotent(pw, str(user_home), env)

    log("Step 3/5: Verifying Zsh runtime for tester (with PATH-clobbering /etc/zsh/zshrc)...")
    inject_hostile_etc_zshrc()
    verify_zsh_for_account(
        pw,
        expected_editor="nvim",
        expected_path_prefix=f"{user_home}/.local/bin:{user_home}/.local/share/mise/shims:/usr/lib/jellyfin-ffmpeg:",
        expect_libva_ihd=True,
        expect_vim_alias_nvim=True,
        expect_nvim=True,
        expect_migrated_env=True,
    )

    log("Step 4/5: Verifying root router provisioning...")
    verify_root_account(repo_dir)

    log("Step 5/5: Verifying `make rerun-linux-scripts` (PTY sudo) and `make update` single root sync (130ec93)...")
    run_as_user(pw, ["sudo", "-k"], cwd=str(repo_dir), env=env, timeout=15)
    drive_pty_command(
        pw,
        ["make", "rerun-linux-scripts"],
        cwd=repo_dir,
        env=env,
        rules=[sudo_password_rule(SUDO_PROMPT_RE, TEST_PASS, max_matches=4)],
        timeout=300,
    )

    # Clear 50-linux-root-router.sh entryState before `make update` so it WOULD run
    # inside `chezmoi apply` if DOTFILES_SKIP_ROOT_ROUTER=1 were missing (proves 130ec93).
    run_as_user(
        pw,
        [
            "chezmoi",
            "state",
            "delete",
            "--bucket=entryState",
            f"--key={user_home}/.chezmoiscripts/50-linux-root-router.sh",
        ],
        cwd=str(repo_dir),
        env=env,
        timeout=30,
    )
    run_as_user(pw, ["sudo", "-k"], cwd=str(repo_dir), env=env, timeout=15)
    transcript = drive_pty_command(
        pw,
        ["make", "update"],
        cwd=repo_dir,
        env=env,
        rules=[sudo_password_rule(SUDO_PROMPT_RE, TEST_PASS, max_matches=6)],
        timeout=600,
    )
    root_stage_count = transcript.count("Staging root-owned snapshot")
    assert root_stage_count == 1, (
        f"make update should stage root snapshot exactly once (130ec93), saw {root_stage_count}:\n{transcript[-4000:]}"
    )

    log("SCENARIO workstation-jellyfin PASSED!")


def run_router_debian(src_repo: Path) -> None:
    log("=== Scenario: router-debian (Debian interactive PTY router + password sudo + root router) ===")
    pw = setup_test_user()
    user_home = Path(pw.pw_dir)
    repo_dir = user_home / "dotfiles"
    prepare_repo_for_user(src_repo, repo_dir, pw)
    env = user_env(pw)

    rules = [
        *chezmoi_base_prompt_rules(
            profile_key="r",
            mirrors_key="n",
            git_name="Router E2E",
            git_email="router@example.com",
        ),
        PromptRule.compile("linux_root_router", r"Also install router profile for root[^\n]*\?[^\n]*\n>\s*", "y"),
        sudo_password_rule(SUDO_PROMPT_RE, TEST_PASS, max_matches=6),
    ]
    drive_pty_command(pw, ["bash", str(repo_dir / "bootstrap.sh")], cwd=repo_dir, env=env, rules=rules, timeout=600)

    parsed = tomllib.loads((user_home / ".config" / "chezmoi" / "chezmoi.toml").read_text(encoding="utf-8"))
    assert parsed["data"]["profile"] == "router", parsed
    assert not (user_home / ".cargo" / "config.toml").exists(), "router must not create cargo config"
    assert not (user_home / ".config" / "nvim").exists() and not (user_home / ".config" / "nvim").is_symlink(), (
        "router must not symlink ~/.config/nvim"
    )
    assert (user_home / ".vimrc").is_symlink(), "router must have ~/.vimrc symlink"
    router_mise_cfg = (user_home / ".config" / "mise" / "config.toml").read_text(encoding="utf-8")
    assert "neovim" not in router_mise_cfg, "router mise config must skip neovim"
    git_cfg = (user_home / ".config" / "git" / "config").read_text(encoding="utf-8")
    assert "gpgsign" not in git_cfg, "router must not enable git SSH signing"
    assert "editor = vim" in git_cfg, f"router git editor should be vim:\n{git_cfg}"
    zshenv = (user_home / ".zshenv").read_text(encoding="utf-8")
    assert "PNPM_HOME" not in zshenv and ".cargo/bin" not in zshenv, "router PATH should stay trimmed (3f77feb)"

    assert_chezmoi_idempotent(pw, str(user_home), env)

    inject_hostile_etc_zshrc()
    verify_zsh_for_account(
        pw,
        expected_editor="vim",
        expected_path_prefix=f"{user_home}/.local/bin:{user_home}/.local/share/mise/shims:",
        expect_libva_ihd=False,
        expect_vim_alias_nvim=False,
        expect_nvim=False,
    )
    verify_root_account(repo_dir)
    log("SCENARIO router-debian PASSED!")


def run_non_interactive_skip(src_repo: Path) -> None:
    log("=== Scenario: non-interactive-skip (non-TTY sudo graceful skip + recovery hints c252c73) ===")
    pw = setup_test_user()
    user_home = Path(pw.pw_dir)
    repo_dir = user_home / "dotfiles"
    prepare_repo_for_user(src_repo, repo_dir, pw)
    env = user_env(
        pw,
        extra={
            "DOTFILES_PROFILE": "router",
            "DOTFILES_USE_MIRRORS": "false",
            "DOTFILES_GIT_NAME": "NonTTY User",
            "DOTFILES_GIT_EMAIL": "nontty@example.com",
            "DOTFILES_LINUX_ROOT_ROUTER": "true",
        },
    )

    # Explicitly clear any sudo timestamp and run WITHOUT a PTY (stdin=DEVNULL).
    run_as_user(pw, ["sudo", "-k"], cwd=str(repo_dir), env=env, timeout=15)
    res = run_as_user(pw, ["bash", str(repo_dir / "bootstrap.sh")], cwd=str(repo_dir), env=env, timeout=600)
    assert res.returncode == 0, f"Non-interactive bootstrap failed (rc={res.returncode}):\n{res.stdout}\n{res.stderr}"
    combined = res.stdout + res.stderr
    assert "Skipping native Linux packages (non-interactive shell without passwordless sudo)." in combined, combined
    assert "make rerun-linux-scripts" in combined, f"Missing recovery hint in:\n{combined}"
    assert "Skipping root router setup (non-interactive shell without passwordless sudo)." in combined, combined
    assert "make deploy-root" in combined, f"Missing root recovery hint in:\n{combined}"
    assert not Path("/root/.local/share/chezmoi").exists(), "Root snapshot should not be created when sudo skipped"
    log("SCENARIO non-interactive-skip PASSED!")


def main() -> int:
    parser = argparse.ArgumentParser(description="In-container Linux PTY E2E tests for dotfiles")
    parser.add_argument(
        "--scenario",
        choices=("workstation-jellyfin", "router-debian", "non-interactive-skip"),
        required=True,
    )
    parser.add_argument("--repo", default="/src", help="Read-only mounted repo path inside container")
    args = parser.parse_args()

    src_repo = Path(args.repo).resolve()
    if args.scenario == "workstation-jellyfin":
        run_workstation_jellyfin(src_repo)
    elif args.scenario == "router-debian":
        run_router_debian(src_repo)
    elif args.scenario == "non-interactive-skip":
        run_non_interactive_skip(src_repo)
    return 0


if __name__ == "__main__":
    sys.exit(main())
