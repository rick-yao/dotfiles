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
  --root-router / --no-root-router           Enable or disable automatic Linux root router setup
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
    --root-router)
      export DOTFILES_LINUX_ROOT_ROUTER="true"
      shift
      ;;
    --no-root-router)
      export DOTFILES_LINUX_ROOT_ROUTER="false"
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

if [[ "$(uname -s)" == "Linux" && "$(id -u)" -eq 0 ]]; then
  if [[ -n "${DOTFILES_PROFILE:-}" && "$DOTFILES_PROFILE" != "router" ]]; then
    echo "[bootstrap] Running as root on Linux; enforcing 'router' profile."
  fi
  export DOTFILES_PROFILE="router"
  export DOTFILES_LINUX_ROOT_ROUTER="false"
fi

if ! command -v chezmoi >/dev/null 2>&1; then
  if [[ "$(uname -s)" == "Linux" && "$(id -u)" -eq 0 && -n "${DOTFILES_USER_CHEZMOI:-}" && -f "$DOTFILES_USER_CHEZMOI" && -x "$DOTFILES_USER_CHEZMOI" ]]; then
    install -m 0755 -o 0 -g 0 "$DOTFILES_USER_CHEZMOI" "$HOME/.local/bin/chezmoi"
  else
    echo "[bootstrap] Installing chezmoi into ~/.local/bin..."
    sh -c "$(curl -fsLS get.chezmoi.io)" -- -b "$HOME/.local/bin"
  fi
fi

if ! command -v mise >/dev/null 2>&1; then
  if [[ "$(uname -s)" == "Linux" && "$(id -u)" -eq 0 && -n "${DOTFILES_USER_MISE:-}" && -f "$DOTFILES_USER_MISE" && -x "$DOTFILES_USER_MISE" ]]; then
    install -m 0755 -o 0 -g 0 "$DOTFILES_USER_MISE" "$HOME/.local/bin/mise"
  else
    echo "[bootstrap] Installing mise into ~/.local/bin..."
    curl -fsSL https://mise.run | sh
  fi
fi

# Use local repository if running from a cloned checkout; otherwise clone via chezmoi.
CHEZMOI_INIT_ARGS=()
if [[ -n "$SCRIPT_DIR" && -f "$SCRIPT_DIR/.chezmoiroot" ]]; then
  if [[ "$(uname -s)" == "Linux" && "$(id -u)" -eq 0 && ! -O "$SCRIPT_DIR" && "$DRY_RUN" -eq 0 ]]; then
    ROOT_SRC="$HOME/.local/share/chezmoi"
    STAGE_SRC="${ROOT_SRC}.staging.$$"
    echo "[bootstrap] Staging root-owned snapshot from $SCRIPT_DIR into $ROOT_SRC..."
    mkdir -p "$(dirname "$ROOT_SRC")" "$STAGE_SRC"
    trap 'rm -rf "$STAGE_SRC"' EXIT
    cp "$SCRIPT_DIR/.chezmoiroot" "$STAGE_SRC/.chezmoiroot"
    cp -R "$SCRIPT_DIR/home" "$STAGE_SRC/home"
    cp -R "$SCRIPT_DIR/config" "$STAGE_SRC/config"
    rm -rf \
      "$STAGE_SRC/config/zsh/nvim-secrets.env" \
      "$STAGE_SRC/config/zsh/API_KEYS" \
      "$STAGE_SRC/config/zsh/local.zsh" \
      "$STAGE_SRC/config/tmux/tmux_plugin" \
      "$STAGE_SRC/config/nvim"
    find "$STAGE_SRC" -name .git -exec rm -rf {} +
    chown -hR 0:0 "$STAGE_SRC"
    find "$STAGE_SRC" ! -type l -exec chmod go-w {} +
    rm -rf "${ROOT_SRC}.old"
    if [[ -e "$ROOT_SRC" ]]; then
      mv "$ROOT_SRC" "${ROOT_SRC}.old"
    fi
    mv "$STAGE_SRC" "$ROOT_SRC"
    rm -rf "${ROOT_SRC}.old"
    trap - EXIT
    CHEZMOI_INIT_ARGS+=(--source "$ROOT_SRC")
  else
    echo "[bootstrap] Initializing chezmoi from local repo: $SCRIPT_DIR"
    if [[ -f "$SCRIPT_DIR/.gitmodules" ]] && command -v git >/dev/null 2>&1; then
      if [[ "$(id -u)" -ne 0 || -O "$SCRIPT_DIR" ]]; then
        git -C "$SCRIPT_DIR" submodule update --init --recursive || true
      fi
    fi
    CHEZMOI_INIT_ARGS+=(--source "$SCRIPT_DIR")
  fi
else
  echo "[bootstrap] Initializing chezmoi from remote repo: $REPO_URL"
  CHEZMOI_INIT_ARGS+=("$REPO_URL")
fi

if [[ "${#EXTRA_CHEZMOI_ARGS[@]}" -gt 0 ]]; then
  CHEZMOI_INIT_ARGS+=("${EXTRA_CHEZMOI_ARGS[@]}")
fi

if [[ "$DRY_RUN" -eq 1 ]]; then
  chezmoi init --progress=false "${CHEZMOI_INIT_ARGS[@]}"
  chezmoi diff --exclude=externals
else
  chezmoi init --apply --progress=false "${CHEZMOI_INIT_ARGS[@]}"
fi
