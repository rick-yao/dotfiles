# Rick's Dotfiles — chezmoi + mise + Homebrew (Brewfile)
REPO_DIR := $(CURDIR)
PATH := $(HOME)/.local/bin:$(HOME)/.local/share/mise/shims:$(PATH)
export PATH

.PHONY: help bootstrap try-shell clean-preview deploy deploy-dry deploy-router deploy-router-dry \
	diff apply reconfigure update upgrade-tools self-upgrade refresh-cache gc doctor

help:
	@echo "Available targets:"
	@echo "  make try-shell          Build & enter isolated Nix-free preview Zsh (zsh-new)"
	@echo "  make clean-preview      Remove isolated preview environment & zsh-new"
	@echo "  make deploy             Bootstrap & apply workstation config (macOS / Linux)"
	@echo "  make deploy-dry         Preview workstation changes without applying"
	@echo "  make deploy-router      Bootstrap & apply lightweight router profile"
	@echo "  make deploy-router-dry  Preview router changes without applying"
	@echo "  make diff               Show pending chezmoi diffs"
	@echo "  make apply              Apply chezmoi changes"
	@echo "  make reconfigure        Re-run interactive chezmoi init prompts"
	@echo "  make update             Pull latest repo + submodules, apply, and upgrade tools"
	@echo "  make upgrade-tools      Upgrade mise tools (and Homebrew on macOS)"
	@echo "  make self-upgrade       Upgrade chezmoi and mise themselves"
	@echo "  make refresh-cache      Rebuild pre-compiled Zsh init caches"
	@echo "  make gc                 Prune unused mise / Homebrew caches"
	@echo "  make doctor             Check chezmoi and mise health"

bootstrap:
	./bootstrap.sh

try-shell:
	./try-shell.sh

clean-preview:
	./try-shell.sh --clean

deploy:
	./bootstrap.sh --profile workstation

deploy-dry:
	./bootstrap.sh --profile workstation --dry-run

deploy-router:
	./bootstrap.sh --profile router

deploy-router-dry:
	./bootstrap.sh --profile router --dry-run

diff:
	chezmoi diff --exclude=externals

apply:
	chezmoi apply

reconfigure:
	chezmoi init --source "$(REPO_DIR)" --prompt

update:
	git pull --rebase
	git submodule update --init --recursive
	chezmoi apply --refresh-externals
	$(MAKE) upgrade-tools
	$(MAKE) refresh-cache

upgrade-tools:
	mise upgrade --yes
	@if command -v brew >/dev/null 2>&1; then \
		brew update && brew upgrade && \
		brew bundle install --file="$$HOME/.config/Brewfile" && \
		brew bundle cleanup --file="$$HOME/.config/Brewfile" --force --zap --formula --cask --tap; \
	fi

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
	$(MAKE) refresh-cache

refresh-cache:
	@if [ -x "$$HOME/.local/bin/refresh-zsh-cache" ]; then \
		"$$HOME/.local/bin/refresh-zsh-cache" all; \
	fi

gc:
	@if command -v mise >/dev/null 2>&1; then \
		mise prune --yes; \
		mise cache clear; \
	fi
	@if command -v brew >/dev/null 2>&1; then \
		brew cleanup -s --prune=all; \
		brew autoremove; \
	fi

doctor:
	@command -v chezmoi >/dev/null 2>&1 && chezmoi doctor || echo "chezmoi not installed"
	@command -v mise >/dev/null 2>&1 && mise doctor || echo "mise not installed"
