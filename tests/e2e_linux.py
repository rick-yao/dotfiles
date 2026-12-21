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
import tempfile
import textwrap
import time
import tomllib
from pathlib import Path

from pty_driver import PromptRule, PtyError, PtySession

TEST_USER = "tester"
TEST_PASS = "linux-e2e-pass"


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
    if dst_repo.exists():
        shutil.rmtree(dst_repo)
    dst_repo.mkdir(parents=True)

    def _ignore(_directory: str, names: list[str]) -> set[str]:
        return {n for n in names if n in {".git", ".DS_Store", "__pycache__"}}

    for rel in (".chezmoiroot", ".gitignore", "bootstrap.sh", "Makefile"):
        if (src_repo / rel).exists():
            shutil.copy2(src_repo / rel, dst_repo / rel)
    shutil.copytree(src_repo / "home", dst_repo / "home", symlinks=True, ignore=_ignore)
    shutil.copytree(src_repo / "config", dst_repo / "config", symlinks=True, ignore=_ignore)

    # Set up a real local git repository + local bare origin so `make update` can run `git pull --rebase`.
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


def seed_legacy_nix_state(user_home: Path, pw: pwd.struct_passwd) -> None:
    """Pre-seed legacy Nix symlinks, ~/.gitconfig, and ~/.config/zsh-nix/.zsh_history (2dba582)."""
    (user_home / ".gitconfig").write_text("[user]\n\tname = Legacy\n", encoding="utf-8")
    legacy_store = user_home / ".legacy-nix-store"
    legacy_zsh = legacy_store / "zsh"
    legacy_zsh.mkdir(parents=True, exist_ok=True)
    (legacy_zsh / "API_KEYS").write_text("export E2E_API_KEY_LOADED=1\n", encoding="utf-8")
    (legacy_zsh / "local.zsh").write_text("export E2E_LOCAL_ZSH_LOADED=1\n", encoding="utf-8")
    (legacy_zsh / "nvim-secrets.env").write_text("SECRET=preserved\n", encoding="utf-8")
    (legacy_store / "tmux").mkdir(parents=True, exist_ok=True)
    (legacy_store / "ssh").mkdir(parents=True, exist_ok=True)

    cfg = user_home / ".config"
    cfg.mkdir(parents=True, exist_ok=True)
    for name in ("zsh", "tmux", "ssh"):
        target = cfg / name
        if target.is_symlink() or target.exists():
            if target.is_dir() and not target.is_symlink():
                shutil.rmtree(target)
            else:
                target.unlink()
        target.symlink_to(legacy_store / name)

    zsh_nix = cfg / "zsh-nix"
    zsh_nix.mkdir(parents=True, exist_ok=True)
    (zsh_nix / ".zsh_history").write_text(": 1700000000:0;echo migrated-linux-history\n", encoding="utf-8")
    run(["chown", "-R", f"{pw.pw_uid}:{pw.pw_gid}", str(user_home)])


def user_env(pw: pwd.struct_passwd, *, extra: dict[str, str] | None = None) -> dict[str, str]:
    home = pw.pw_dir
    env = {
        "HOME": home,
        "USER": pw.pw_name,
        "LOGNAME": pw.pw_name,
        "SHELL": "/bin/bash",
        "TERM": "xterm-256color",
        "LANG": "C.UTF-8",
        "PATH": f"{home}/.local/bin:{home}/.local/share/mise/shims:/usr/local/sbin:/usr/local/bin:/usr/sbin:/usr/bin:/sbin:/bin",
    }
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
    stdin_devnull: bool = True,
) -> subprocess.CompletedProcess[str]:
    def _drop_privs() -> None:
        os.initgroups(pw.pw_name, pw.pw_gid)
        os.setgid(pw.pw_gid)
        os.setuid(pw.pw_uid)

    return subprocess.run(
        cmd,
        cwd=cwd,
        env=env,
        stdin=subprocess.DEVNULL if stdin_devnull else None,
        capture_output=True,
        text=True,
        timeout=timeout,
        preexec_fn=_drop_privs,
    )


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
    expect_migrated_env: bool = False,
) -> None:
    """Verify both non-ZLE `zsh -i -c` and real PTY `zsh -i` for a Linux user or root."""
    label = pw.pw_name
    env = user_env(pw, extra={"SHELL": "/usr/bin/zsh"})
    log(f"Verifying non-ZLE `zsh -i -c` for {label}...")
    probe = (
        'print -r -- "EDITOR=$EDITOR|LIBVA=${LIBVA_DRIVER_NAME:-}|API=${E2E_API_KEY_LOADED:-}|'
        'LOCAL=${E2E_LOCAL_ZSH_LOADED:-}|VIM_ALIAS=$(alias vim 2>/dev/null || echo none)|PATH=$PATH"'
    )
    res = run_as_user(pw, ["zsh", "-i", "-c", probe], cwd=pw.pw_dir, env=env, timeout=30)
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

    path_line = [line for line in res.stdout.splitlines() if "PATH=" in line][-1]
    path_val = path_line.split("PATH=", 1)[1]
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
        if pw.pw_uid == 0:
            assert "|nvim:missing" in summary, f"root must NOT have nvim installed: {summary}"
        else:
            assert "|nvim:missing" not in summary, f"{label} missing nvim in interactive zsh: {summary}"
        sess.sendline("exit")
        rc = sess.drive([], timeout=15, check_final_tty=True)
        assert rc == 0, f"{label} interactive zsh exited with rc={rc}\n{sess.clean_transcript}"
        for bad in ("command not found", "no such widget", "can only be called from widget", "parse error"):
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

    # Regression fbafd87: root's mise config must ignore /home and not pick up tester's mise configs.
    root_mise_cfg = Path("/root/.config/mise/config.toml").read_text(encoding="utf-8")
    assert 'ignored_config_paths = ["/home"]' in root_mise_cfg, root_mise_cfg
    assert "neovim" not in root_mise_cfg, "root mise config must skip neovim (f1ba43f)"
    assert not Path("/root/.config/nvim").exists() and not Path("/root/.config/nvim").is_symlink()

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

    # Second-run idempotency for root (catches .zwc drift 76faf69).
    diff_res = run_as_user(root_pw, ["chezmoi", "diff"], cwd="/root", env=root_env, timeout=60)
    assert diff_res.returncode == 0, diff_res.stderr
    assert diff_res.stdout.strip() == "", f"Expected empty root `chezmoi diff`, got:\n{diff_res.stdout}"
    apply_res = run_as_user(root_pw, ["chezmoi", "apply", "--progress=false"], cwd="/root", env=root_env, timeout=120)
    assert apply_res.returncode == 0, apply_res.stderr

    verify_zsh_for_account(
        root_pw,
        expected_editor="vim",
        expected_path_prefix="/root/.local/bin:/root/.local/share/mise/shims:",
        expect_libva_ihd=False,
        expect_vim_alias_nvim=False,
    )


def run_workstation_jellyfin(src_repo: Path) -> None:
    log("=== Scenario: workstation-jellyfin (Ubuntu interactive PTY + password sudo + root router) ===")
    pw = setup_test_user()
    user_home = Path(pw.pw_dir)
    repo_dir = user_home / "dotfiles"
    prepare_repo_for_user(src_repo, repo_dir, pw)
    seed_legacy_nix_state(user_home, pw)
    env = user_env(pw)

    log("Step 1/5: Driving interactive `./bootstrap.sh` as tester in real PTY...")
    rules = [
        PromptRule.compile("profile", r"Select machine profile\?[^\n]*\n>\s*", "w"),
        PromptRule.compile("use_mirrors", r"Use China mirrors[^\n]*\?[^\n]*\n>\s*", "n"),
        PromptRule.compile("git_name", r"Git user\.name\?[^\n]*\n>\s*", "Linux E2E\r"),
        PromptRule.compile("git_email", r"Git user\.email\?[^\n]*\n>\s*", "linux-e2e@example.com\r"),
        PromptRule.compile("linux_ffmpeg", r"Linux FFmpeg provider\?[^\n]*\n>\s*", "j"),
        PromptRule.compile("linux_root_router", r"Also install router profile for root[^\n]*\?[^\n]*\n>\s*", "y"),
        PromptRule.compile(
            "sudo_password",
            r"\[sudo\] password for tester:\s*",
            TEST_PASS + "\r",
            max_matches=6,
            required=True,
            check_cooked=True,
            allow_noecho=True,
        ),
    ]

    with PtySession(
        ["bash", str(repo_dir / "bootstrap.sh")],
        cwd=str(repo_dir),
        env=env,
        uid=pw.pw_uid,
        gid=pw.pw_gid,
        username=pw.pw_name,
    ) as sess:
        rc = sess.drive(rules, timeout=900)
        if rc != 0:
            raise PtyError(f"bootstrap.sh exited with rc={rc}\n{sess.clean_transcript[-8000:]}")

    log("Step 2/5: Verifying tester config, legacy migration, jellyfin-ffmpeg, and idempotency...")
    parsed = tomllib.loads((user_home / ".config" / "chezmoi" / "chezmoi.toml").read_text(encoding="utf-8"))
    assert parsed.get("progress") is False, parsed
    data = parsed["data"]
    assert data["profile"] == "workstation", data
    assert data["use_mirrors"] is False, data
    assert data["linux_ffmpeg"] == "jellyfin", data
    assert data["linux_root_router"] is True, data

    assert not (user_home / ".gitconfig").exists()
    zsh_dir = user_home / ".config" / "zsh"
    assert zsh_dir.is_dir() and not zsh_dir.is_symlink()
    for f in ("API_KEYS", "local.zsh", "nvim-secrets.env", ".zsh_history"):
        assert (zsh_dir / f).is_file(), f"Missing migrated/preserved {f}"
    assert "migrated-linux-history" in (zsh_dir / ".zsh_history").read_text(encoding="utf-8")

    # Verify real apt packages: jellyfin-ffmpeg7 + vainfo + vim + zsh (7c67edc, 2c308ed).
    ff_res = run(["/usr/lib/jellyfin-ffmpeg/ffmpeg", "-version"], capture_output=True)
    assert "ffmpeg version" in ff_res.stdout, ff_res.stdout
    assert shutil.which("vainfo"), "vainfo must be installed for jellyfin-ffmpeg"
    assert shutil.which("vim"), "vim must be installed in base Linux packages"
    assert shutil.which("zsh"), "zsh must be installed in base Linux packages"

    # Second-run idempotency for tester (catches .zwc drift 76faf69).
    diff_res = run_as_user(pw, ["chezmoi", "diff"], cwd=str(user_home), env=env, timeout=60)
    assert diff_res.returncode == 0, diff_res.stderr
    assert diff_res.stdout.strip() == "", f"Expected empty tester `chezmoi diff`, got:\n{diff_res.stdout}"
    apply_res = run_as_user(pw, ["chezmoi", "apply", "--progress=false"], cwd=str(user_home), env=env, timeout=120)
    assert apply_res.returncode == 0, apply_res.stderr

    log("Step 3/5: Verifying Zsh runtime for tester (with PATH-clobbering /etc/zsh/zshrc)...")
    inject_hostile_etc_zshrc()
    verify_zsh_for_account(
        pw,
        expected_editor="nvim",
        expected_path_prefix=f"{user_home}/.local/bin:{user_home}/.local/share/mise/shims:/usr/lib/jellyfin-ffmpeg:",
        expect_libva_ihd=True,
        expect_vim_alias_nvim=True,
        expect_migrated_env=True,
    )

    log("Step 4/5: Verifying root router provisioning...")
    verify_root_account(repo_dir)

    log("Step 5/5: Verifying `make rerun-linux-scripts` (PTY sudo) and `make update` single root sync (130ec93)...")
    run_as_user(pw, ["sudo", "-k"], cwd=str(repo_dir), env=env, timeout=15)
    with PtySession(
        ["make", "rerun-linux-scripts"],
        cwd=str(repo_dir),
        env=env,
        uid=pw.pw_uid,
        gid=pw.pw_gid,
        username=pw.pw_name,
    ) as sess:
        rerun_rules = [
            PromptRule.compile(
                "sudo_password",
                r"\[sudo\] password for tester:\s*",
                TEST_PASS + "\r",
                max_matches=4,
                required=True,
                check_cooked=True,
                allow_noecho=True,
            ),
        ]
        rc = sess.drive(rerun_rules, timeout=300)
        assert rc == 0, f"make rerun-linux-scripts failed (rc={rc}):\n{sess.clean_transcript[-4000:]}"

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
    with PtySession(
        ["make", "update"],
        cwd=str(repo_dir),
        env=env,
        uid=pw.pw_uid,
        gid=pw.pw_gid,
        username=pw.pw_name,
    ) as sess:
        update_rules = [
            PromptRule.compile(
                "sudo_password",
                r"\[sudo\] password for tester:\s*",
                TEST_PASS + "\r",
                max_matches=6,
                required=True,
                check_cooked=True,
                allow_noecho=True,
            ),
        ]
        rc = sess.drive(update_rules, timeout=600)
        assert rc == 0, f"make update failed (rc={rc}):\n{sess.clean_transcript[-4000:]}"
        root_stage_count = sess.clean_transcript.count("Staging root-owned snapshot")
        assert root_stage_count == 1, (
            f"make update should stage root snapshot exactly once (130ec93), saw {root_stage_count}:\n"
            f"{sess.clean_transcript[-4000:]}"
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
        PromptRule.compile("profile", r"Select machine profile\?[^\n]*\n>\s*", "r"),
        PromptRule.compile("use_mirrors", r"Use China mirrors[^\n]*\?[^\n]*\n>\s*", "n"),
        PromptRule.compile("git_name", r"Git user\.name\?[^\n]*\n>\s*", "Router E2E\r"),
        PromptRule.compile("git_email", r"Git user\.email\?[^\n]*\n>\s*", "router@example.com\r"),
        PromptRule.compile("linux_root_router", r"Also install router profile for root[^\n]*\?[^\n]*\n>\s*", "y"),
        PromptRule.compile(
            "sudo_password",
            r"\[sudo\] password for tester:\s*",
            TEST_PASS + "\r",
            max_matches=6,
            required=True,
            check_cooked=True,
            allow_noecho=True,
        ),
    ]

    with PtySession(
        ["bash", str(repo_dir / "bootstrap.sh")],
        cwd=str(repo_dir),
        env=env,
        uid=pw.pw_uid,
        gid=pw.pw_gid,
        username=pw.pw_name,
    ) as sess:
        rc = sess.drive(rules, timeout=600)
        if rc != 0:
            raise PtyError(f"router bootstrap.sh exited with rc={rc}\n{sess.clean_transcript[-8000:]}")

    parsed = tomllib.loads((user_home / ".config" / "chezmoi" / "chezmoi.toml").read_text(encoding="utf-8"))
    assert parsed["data"]["profile"] == "router", parsed
    assert not (user_home / ".cargo" / "config.toml").exists(), "router must not create cargo config"
    git_cfg = (user_home / ".config" / "git" / "config").read_text(encoding="utf-8")
    assert "gpgsign" not in git_cfg, "router must not enable git SSH signing"
    zshenv = (user_home / ".zshenv").read_text(encoding="utf-8")
    assert "PNPM_HOME" not in zshenv and ".cargo/bin" not in zshenv, "router PATH should stay trimmed (3f77feb)"

    diff_res = run_as_user(pw, ["chezmoi", "diff"], cwd=str(user_home), env=env, timeout=60)
    assert diff_res.returncode == 0 and diff_res.stdout.strip() == "", diff_res.stdout + diff_res.stderr

    inject_hostile_etc_zshrc()
    verify_zsh_for_account(
        pw,
        expected_editor="nvim",
        expected_path_prefix=f"{user_home}/.local/bin:{user_home}/.local/share/mise/shims:",
        expect_libva_ihd=False,
        expect_vim_alias_nvim=True,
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
