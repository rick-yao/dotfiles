# Rick's Dotfiles — chezmoi + mise + Homebrew (Brewfile)
REPO_DIR := $(CURDIR)
PATH := $(HOME)/.local/bin:$(HOME)/.local/share/mise/shims:$(PATH)
export PATH

.PHONY: help bootstrap deploy deploy-dry deploy-router deploy-router-dry \
	deploy-root rerun-linux-scripts diff apply reconfigure update upgrade-tools self-upgrade refresh-cache gc doctor \
	test-macos test-macos-full test-linux

# Helper: run a shell snippet as root on Linux when linux_root_router is enabled and sudo is usable.
define LINUX_ROOT_RUN
	@if [ "$$(uname -s)" = "Linux" ] && [ "$$(id -u)" -ne 0 ] && command -v sudo >/dev/null 2>&1; then \
		if command -v chezmoi >/dev/null 2>&1 && [ "$$(chezmoi execute-template '{{ dig "linux_root_router" false . }}' 2>/dev/null)" = "true" ]; then \
			if [ -t 0 ] || sudo -n true 2>/dev/null; then \
				sudo -H env \
					$${http_proxy:+http_proxy="$$http_proxy"} \
					$${https_proxy:+https_proxy="$$https_proxy"} \
					$${all_proxy:+all_proxy="$$all_proxy"} \
					$${no_proxy:+no_proxy="$$no_proxy"} \
					$${HTTP_PROXY:+HTTP_PROXY="$$HTTP_PROXY"} \
					$${HTTPS_PROXY:+HTTPS_PROXY="$$HTTPS_PROXY"} \
					$${ALL_PROXY:+ALL_PROXY="$$ALL_PROXY"} \
					$${NO_PROXY:+NO_PROXY="$$NO_PROXY"} \
					bash -c 'cd "$$HOME"; export MISE_IGNORED_CONFIG_PATHS="/home"; export PATH="$$HOME/.local/bin:$$HOME/.local/share/mise/shims:/usr/local/sbin:/usr/local/bin:/usr/sbin:/usr/bin:/sbin:/bin"; $(1)'; \
			fi; \
		fi; \
	fi
endef

help:
	@echo "Available targets:"
	@echo "  make deploy             Bootstrap & apply workstation config (macOS / Linux; Linux also provisions root as router)"
	@echo "  make deploy-dry         Preview workstation changes without applying"
	@echo "  make deploy-router      Bootstrap & apply lightweight router profile (Linux also provisions root as router)"
	@echo "  make deploy-router-dry  Preview router changes without applying"
	@echo "  make deploy-root        Linux only: sync & apply lightweight router profile to root"
	@echo "  make rerun-linux-scripts Linux only: force re-run sudo-gated Linux package & root scripts"
	@echo "  make diff               Show pending chezmoi diffs"
	@echo "  make apply              Apply chezmoi changes"
	@echo "  make reconfigure        Re-run interactive chezmoi init prompts"
	@echo "  make update             Pull latest repo + submodules, apply, and upgrade tools"
	@echo "  make upgrade-tools      Upgrade mise tools (and Homebrew on macOS)"
	@echo "  make self-upgrade       Upgrade chezmoi and mise themselves"
	@echo "  make refresh-cache      Rebuild pre-compiled Zsh init caches"
	@echo "  make gc                 Prune unused mise / Homebrew caches"
	@echo "  make doctor             Check chezmoi and mise health"
	@echo "  make test-macos         macOS: run sandboxed interactive PTY E2E verification (fast)"
	@echo "  make test-macos-full    macOS: run interactive PTY E2E verification with real mise install"
	@echo "  make test-linux         Linux (Docker): run container PTY E2E tests (SCENARIO=all|workstation-jellyfin|router-debian|non-interactive-skip)"

bootstrap:
	./bootstrap.sh

deploy:
	./bootstrap.sh --profile workstation

deploy-dry:
	./bootstrap.sh --profile workstation --dry-run

deploy-router:
	./bootstrap.sh --profile router

deploy-router-dry:
	./bootstrap.sh --profile router --dry-run

deploy-root:
	@if [ "$$(uname -s)" != "Linux" ]; then \
		echo "[dotfiles] deploy-root is only applicable on Linux."; \
	elif [ "$$(id -u)" -eq 0 ]; then \
		./bootstrap.sh --profile router $(ROOT_EXTRA_ARGS); \
	else \
		if ! command -v sudo >/dev/null 2>&1; then \
			echo "[dotfiles] sudo is required to deploy root router profile." >&2; \
			exit 1; \
		fi; \
		mirrors="$${DOTFILES_USE_MIRRORS:-$$(chezmoi execute-template '{{ dig "use_mirrors" true . }}' 2>/dev/null || echo true)}"; \
		git_name="$${DOTFILES_GIT_NAME:-$$(chezmoi execute-template '{{ dig "git_name" "Rick Yao" . }}' 2>/dev/null || echo "Rick Yao")}"; \
		git_email="$${DOTFILES_GIT_EMAIL:-$$(chezmoi execute-template '{{ dig "git_email" "abneryaoo@gmail.com" . }}' 2>/dev/null || echo "abneryaoo@gmail.com")}"; \
		sudo -H env \
			DOTFILES_PROFILE=router \
			DOTFILES_USE_MIRRORS="$$mirrors" \
			DOTFILES_GIT_NAME="$$git_name" \
			DOTFILES_GIT_EMAIL="$$git_email" \
			DOTFILES_LINUX_ROOT_ROUTER=false \
			DOTFILES_SKIP_LINUX_PACKAGES="$${DOTFILES_SKIP_LINUX_PACKAGES:-0}" \
			$${http_proxy:+http_proxy="$$http_proxy"} \
			$${https_proxy:+https_proxy="$$https_proxy"} \
			$${all_proxy:+all_proxy="$$all_proxy"} \
			$${no_proxy:+no_proxy="$$no_proxy"} \
			$${HTTP_PROXY:+HTTP_PROXY="$$HTTP_PROXY"} \
			$${HTTPS_PROXY:+HTTPS_PROXY="$$HTTPS_PROXY"} \
			$${ALL_PROXY:+ALL_PROXY="$$ALL_PROXY"} \
			$${NO_PROXY:+NO_PROXY="$$NO_PROXY"} \
			"$(REPO_DIR)/bootstrap.sh" --profile router $(ROOT_EXTRA_ARGS); \
	fi

diff:
	chezmoi diff --exclude=externals

rerun-linux-scripts:
	@if [ "$$(uname -s)" != "Linux" ]; then \
		echo "[dotfiles] rerun-linux-scripts is only applicable on Linux."; \
	else \
		chezmoi state delete --bucket=entryState --key="$$HOME/.chezmoiscripts/25-linux-packages.sh" 2>/dev/null || true; \
		chezmoi state delete --bucket=entryState --key="$$HOME/.chezmoiscripts/50-linux-root-router.sh" 2>/dev/null || true; \
		chezmoi apply --progress=false; \
	fi

apply:
	chezmoi apply --progress=false

reconfigure:
	chezmoi init --progress=false --source "$(REPO_DIR)" --prompt

update:
	git pull --rebase
	git submodule update --init --recursive
	DOTFILES_SKIP_ROOT_ROUTER=1 chezmoi apply --progress=false --refresh-externals
	@if [ "$$(uname -s)" = "Linux" ] && [ "$$(id -u)" -ne 0 ] && command -v sudo >/dev/null 2>&1; then \
		if command -v chezmoi >/dev/null 2>&1 && [ "$$(chezmoi execute-template '{{ dig "linux_root_router" false . }}' 2>/dev/null)" = "true" ]; then \
			if [ -t 0 ] || sudo -n true 2>/dev/null; then \
				DOTFILES_SKIP_LINUX_PACKAGES=1 $(MAKE) deploy-root ROOT_EXTRA_ARGS="--refresh-externals"; \
			fi; \
		fi; \
	fi
	$(MAKE) upgrade-tools
	$(MAKE) refresh-cache

upgrade-tools:
	mise upgrade --yes
	@if command -v brew >/dev/null 2>&1; then \
		brew update && brew upgrade && \
		brew bundle install --file="$$HOME/.config/Brewfile" && \
		brew bundle cleanup --file="$$HOME/.config/Brewfile" --force --zap --formula --cask --tap; \
	fi
	$(call LINUX_ROOT_RUN,if command -v mise >/dev/null 2>&1; then MISE_JOBS=1 mise upgrade --yes; fi)

self-upgrade:
	@if command -v chezmoi >/dev/null 2>&1; then \
		chezmoi upgrade; \
	else \
		echo "chezmoi not installed"; \
	fi
	@if command -v mise >/dev/null 2>&1; then \
		mise self-update --yes; \
	else \
		echo "mise not installed"; \
	fi
	$(call LINUX_ROOT_RUN,if command -v chezmoi >/dev/null 2>&1; then chezmoi upgrade; fi; if command -v mise >/dev/null 2>&1; then mise self-update --yes; fi)
	$(MAKE) refresh-cache

refresh-cache:
	@if [ -x "$$HOME/.local/bin/refresh-zsh-cache" ]; then \
		"$$HOME/.local/bin/refresh-zsh-cache" all; \
	fi
	$(call LINUX_ROOT_RUN,if [ -x "$$HOME/.local/bin/refresh-zsh-cache" ]; then "$$HOME/.local/bin/refresh-zsh-cache" all; fi)

gc:
	@if command -v mise >/dev/null 2>&1; then \
		mise prune --yes; \
		mise cache clear; \
	fi
	@if command -v brew >/dev/null 2>&1; then \
		brew cleanup -s --prune=all; \
		brew autoremove; \
	fi
	$(call LINUX_ROOT_RUN,if command -v mise >/dev/null 2>&1; then mise prune --yes; mise cache clear; fi)

doctor:
	@command -v chezmoi >/dev/null 2>&1 && chezmoi doctor || echo "chezmoi not installed"
	@command -v mise >/dev/null 2>&1 && mise doctor || echo "mise not installed"

test-macos:
	@if [ "$$(uname -s)" != "Darwin" ]; then \
		echo "[dotfiles] test-macos must be run on macOS." >&2; \
		exit 1; \
	fi
	python3 tests/e2e_macos.py

test-macos-full:
	@if [ "$$(uname -s)" != "Darwin" ]; then \
		echo "[dotfiles] test-macos-full must be run on macOS." >&2; \
		exit 1; \
	fi
	python3 tests/e2e_macos.py --real-mise

test-linux:
	./tests/run-linux-docker.sh $(or $(SCENARIO),all)
