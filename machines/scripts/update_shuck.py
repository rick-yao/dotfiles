#!/usr/bin/env python3
"""Update home-manager/packages/shuck-sources.json from the latest ewhauser/shuck GitHub release."""

import base64
import json
import os
import sys
import urllib.request
from pathlib import Path

REPO = "ewhauser/shuck"
TARGETS = {
    "aarch64-darwin": "shuck-cli-aarch64-apple-darwin.tar.xz",
    "x86_64-linux": "shuck-cli-x86_64-unknown-linux-musl.tar.xz",
    "aarch64-linux": "shuck-cli-aarch64-unknown-linux-musl.tar.xz",
}

SOURCES_PATH = (
    Path(__file__).resolve().parents[2]
    / "home-manager"
    / "packages"
    / "shuck-sources.json"
)


def fetch_text(url: str) -> str:
    headers = {
        "User-Agent": "dotfiles-update-shuck",
        "Accept": "application/vnd.github+json",
    }
    token = os.environ.get("GITHUB_TOKEN") or os.environ.get("GH_TOKEN")
    if token and "api.github.com" in url:
        headers["Authorization"] = f"Bearer {token}"
    req = urllib.request.Request(url, headers=headers)
    with urllib.request.urlopen(req, timeout=30) as resp:
        return resp.read().decode("utf-8")


def hex_to_sri(hex_digest: str) -> str:
    raw = bytes.fromhex(hex_digest)
    return "sha256-" + base64.b64encode(raw).decode("ascii")


def parse_sha256_sum(text: str) -> dict[str, str]:
    digests: dict[str, str] = {}
    for line in text.splitlines():
        line = line.strip()
        if not line:
            continue
        parts = line.split(None, 1)
        if len(parts) != 2:
            continue
        digest, name = parts
        digests[name.lstrip("*")] = digest.lower()
    return digests


def main() -> int:
    release = json.loads(
        fetch_text(f"https://api.github.com/repos/{REPO}/releases/latest")
    )
    tag = release["tag_name"]
    version = tag.removeprefix("v")

    if SOURCES_PATH.is_file():
        current = json.loads(SOURCES_PATH.read_text(encoding="utf-8"))
        if current.get("version") == version and set(
            current.get("sources", {}).keys()
        ) == set(TARGETS.keys()):
            print(f"shuck is already up to date (v{version})")
            return 0

    sha_url = f"https://github.com/{REPO}/releases/download/{tag}/sha256.sum"
    digests = parse_sha256_sum(fetch_text(sha_url))

    sources: dict[str, dict[str, str]] = {}
    for system, asset in TARGETS.items():
        if asset not in digests:
            print(
                f"error: asset {asset} not found in {sha_url}",
                file=sys.stderr,
            )
            return 1
        sources[system] = {
            "asset": asset,
            "hash": hex_to_sri(digests[asset]),
        }

    payload = {
        "version": version,
        "sources": sources,
    }
    SOURCES_PATH.parent.mkdir(parents=True, exist_ok=True)
    SOURCES_PATH.write_text(
        json.dumps(payload, indent=2) + "\n", encoding="utf-8"
    )
    print(f"Updated {SOURCES_PATH} to shuck v{version}")
    return 0


if __name__ == "__main__":
    raise SystemExit(main())
