#!/usr/bin/env bash
# Launch ephemeral Linux containers to run full interactive PTY E2E tests.
# Works in GitHub Actions (ubuntu-latest) and on any host with Docker installed.
set -euo pipefail

REPO_ROOT="$(cd "$(dirname "${BASH_SOURCE[0]}")/.." && pwd)"
SCENARIO="${1:-all}"

if ! command -v docker >/dev/null 2>&1; then
  echo "[e2e-linux] docker is not installed on this machine." >&2
  echo "[e2e-linux] Linux container E2E runs automatically in GitHub Actions CI (.github/workflows/update.yaml)." >&2
  exit 1
fi

run_container_scenario() {
  local name="$1"
  local image="$2"
  echo "================================================================="
  echo "[e2e-linux] Starting container scenario: ${name} (${image})"
  echo "================================================================="

  local docker_args=(run --rm -v "${REPO_ROOT}:/src:ro")
  for v in GITHUB_TOKEN MISE_GITHUB_TOKEN http_proxy https_proxy all_proxy no_proxy HTTP_PROXY HTTPS_PROXY ALL_PROXY NO_PROXY; do
    if [[ -n "${!v:-}" ]]; then
      docker_args+=(-e "${v}=${!v}")
    fi
  done

  docker "${docker_args[@]}" \
    "${image}" \
    bash -ceu '
      export DEBIAN_FRONTEND=noninteractive
      apt-get update -qq
      apt-get install -y -qq --no-install-recommends \
        ca-certificates curl git make python3 sudo tzdata
      python3 /src/tests/e2e_linux.py --scenario "'"${name}"'" --repo /src
    '
}

case "$SCENARIO" in
  workstation-jellyfin)
    run_container_scenario "workstation-jellyfin" "ubuntu:24.04"
    ;;
  router-debian)
    run_container_scenario "router-debian" "debian:12"
    ;;
  non-interactive-skip)
    run_container_scenario "non-interactive-skip" "ubuntu:24.04"
    ;;
  all)
    run_container_scenario "workstation-jellyfin" "ubuntu:24.04"
    run_container_scenario "router-debian" "debian:12"
    run_container_scenario "non-interactive-skip" "ubuntu:24.04"
    ;;
  *)
    echo "Usage: $0 [all|workstation-jellyfin|router-debian|non-interactive-skip]" >&2
    exit 1
    ;;
esac
