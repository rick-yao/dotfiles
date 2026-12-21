#!/usr/bin/env python3
"""Shared helpers, prompt rules, and assertions for macOS & Linux PTY E2E tests."""

from __future__ import annotations

import os
import shutil
from pathlib import Path
from typing import Mapping

from pty_driver import PromptRule

PASSTHROUGH_ENV_VARS: tuple[str, ...] = (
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
)

ZSH_ERROR_MARKERS: tuple[str, ...] = (
    "command not found",
    "no such widget",
    "can only be called from widget",
    "parse error",
)


def apply_passthrough_env(env: dict[str, str], source: Mapping[str, str] = os.environ) -> dict[str, str]:
    """Forward GitHub tokens & proxy settings into an isolated test environment."""
    for key in PASSTHROUGH_ENV_VARS:
        val = source.get(key)
        if val:
            env[key] = val
    return env


def copy_repo_snapshot(src_repo: Path, dst_repo: Path, *, include_gitignore: bool = False) -> None:
    """Create a clean working-tree copy of the dotfiles repository without .git metadata."""
    if dst_repo.exists():
        shutil.rmtree(dst_repo)
    dst_repo.mkdir(parents=True, exist_ok=True)

    top_files = [".chezmoiroot", "bootstrap.sh", "Makefile"]
    if include_gitignore:
        top_files.append(".gitignore")
    for rel in top_files:
        src_file = src_repo / rel
        if src_file.exists():
            shutil.copy2(src_file, dst_repo / rel)

    def _ignore(_directory: str, names: list[str]) -> set[str]:
        return {n for n in names if n in {".git", ".DS_Store", "__pycache__"}}

    shutil.copytree(src_repo / "home", dst_repo / "home", symlinks=True, ignore=_ignore)
    shutil.copytree(src_repo / "config", dst_repo / "config", symlinks=True, ignore=_ignore)


def seed_local_overrides(home: Path) -> None:
    """Pre-seed a shadowing ~/.gitconfig and machine-local Zsh override files."""
    (home / ".gitconfig").write_text("[user]\n\tname = Shadow\n", encoding="utf-8")

    zsh_dir = home / ".config" / "zsh"
    zsh_dir.mkdir(parents=True, exist_ok=True)
    (zsh_dir / "API_KEYS").write_text("export E2E_API_KEY_LOADED=1\n", encoding="utf-8")
    (zsh_dir / "local.zsh").write_text("export E2E_LOCAL_ZSH_LOADED=1\n", encoding="utf-8")


def assert_home_prepared(home: Path) -> None:
    """Assert 10-prepare-home.sh removed shadowing ~/.gitconfig and kept machine-local Zsh overrides."""
    assert not (home / ".gitconfig").exists(), "Shadowing ~/.gitconfig should be removed"
    zsh_dir = home / ".config" / "zsh"
    for name in ("API_KEYS", "local.zsh"):
        assert (zsh_dir / name).is_file(), f"Expected preserved machine-local file: {name}"


def chezmoi_base_prompt_rules(
    *,
    profile_key: str,
    mirrors_key: str,
    git_name: str,
    git_email: str,
) -> list[PromptRule]:
    """Common interactive `chezmoi init` prompt rules shared by macOS and Linux.

    chezmoi v2.75+ Bubbletea `promptChoiceOnce` and `promptBoolOnce` auto-submit on a
    single unambiguous keystroke (no trailing CR), whereas `promptStringOnce` requires CR.
    """
    return [
        PromptRule.compile("profile", r"Select machine profile\?[^\n]*\n>\s*", profile_key),
        PromptRule.compile("use_mirrors", r"Use China mirrors[^\n]*\?[^\n]*\n>\s*", mirrors_key),
        PromptRule.compile("git_name", r"Git user\.name\?[^\n]*\n>\s*", git_name + "\r"),
        PromptRule.compile("git_email", r"Git user\.email\?[^\n]*\n>\s*", git_email + "\r"),
    ]


def sudo_password_rule(prompt_regex: str, password: str, *, max_matches: int = 6) -> PromptRule:
    """PromptRule for /dev/tty sudo password prompts with cooked-TTY (321d1dc) validation."""
    return PromptRule.compile(
        "sudo_password",
        prompt_regex,
        password + "\r",
        max_matches=max_matches,
        required=True,
        check_cooked=True,
        allow_noecho=True,
    )


def extract_probe_path(stdout: str) -> str:
    """Extract the `PATH=...` field from a Zsh probe line."""
    path_lines = [line for line in stdout.splitlines() if "PATH=" in line]
    assert path_lines, f"Missing PATH= probe line in stdout:\n{stdout}"
    return path_lines[-1].split("PATH=", 1)[1]
