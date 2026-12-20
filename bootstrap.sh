#!/usr/bin/env bash
# Zero-dependency cross-platform bootstrap for macOS, Linux workstations, and low-spec routers.
# Installs chezmoi + mise into ~/.local/bin (no root required) and applies dotfiles.
set -euo pipefail

REPO_URL="${DOTFILES_REPO_URL:-https://github.com/rick-yao/dotfiles.git}"
SCRIPT_DIR="$(cd "$(dirname "${BASH_SOURCE[0]}")" 2>/dev/null && pwd || true)"
DRY_RUN=0
EXTRA_CHEZMOI_ARGS=()

usage() {
  cat <<'EOF'
Usage: ./bootstrap.sh [options]

Options:
  --profile <workstation|router>             Set machine profile non-interactively
  --ffmpeg <jellyfin|mise-conda|system|none> Set Linux workstation FFmpeg provider
  --mirrors / --no-mirrors                   Enable or disable China mirrors
  --dry-run                                  Preview changes without applying
  -h, --help                                 Show this help message
EOF
}

while [[ $# -gt 0 ]]; do
  case "$1" in
    --profile)
      export DOTFILES_PROFILE="${2:?missing value for --profile}"
      shift 2
      ;;
    --ffmpeg)
      export DOTFILES_LINUX_FFMPEG="${2:?missing value for --ffmpeg}"
      shift 2
      ;;
    --mirrors)
      export DOTFILES_USE_MIRRORS="true"
      shift
      ;;
    --no-mirrors)
      export DOTFILES_USE_MIRRORS="false"
      shift
      ;;
    --dry-run)
      DRY_RUN=1
      shift
      ;;
    -h|--help)
      usage
      exit 0
      ;;
    *)
      EXTRA_CHEZMOI_ARGS+=("$1")
      shift
      ;;
  esac
done

export PATH="$HOME/.local/bin:$HOME/.local/share/mise/shims:$PATH"
mkdir -p "$HOME/.local/bin"

if ! command -v chezmoi >/dev/null 2>&1; then
  echo "[bootstrap] Installing chezmoi into ~/.local/bin..."
  sh -c "$(curl -fsLS get.chezmoi.io)" -- -b "$HOME/.local/bin"
fi

if ! command -v mise >/dev/null 2>&1; then
  echo "[bootstrap] Installing mise into ~/.local/bin..."
  curl -fsSL https://mise.run | sh
fi

# Use local repository if running from a cloned checkout; otherwise clone via chezmoi.
CHEZMOI_INIT_ARGS=()
if [[ -n "$SCRIPT_DIR" && -f "$SCRIPT_DIR/.chezmoiroot" ]]; then
  echo "[bootstrap] Initializing chezmoi from local repo: $SCRIPT_DIR"
  if [[ -f "$SCRIPT_DIR/.gitmodules" ]] && command -v git >/dev/null 2>&1; then
    git -C "$SCRIPT_DIR" submodule update --init --recursive || true
  fi
  CHEZMOI_INIT_ARGS+=(--source "$SCRIPT_DIR")
else
  echo "[bootstrap] Initializing chezmoi from remote repo: $REPO_URL"
  CHEZMOI_INIT_ARGS+=("$REPO_URL")
fi

if [[ "$DRY_RUN" -eq 1 ]]; then
  chezmoi init "${CHEZMOI_INIT_ARGS[@]}" "${EXTRA_CHEZMOI_ARGS[@]}"
  chezmoi diff --exclude=externals
else
  chezmoi init --apply "${CHEZMOI_INIT_ARGS[@]}" "${EXTRA_CHEZMOI_ARGS[@]}"
fi
