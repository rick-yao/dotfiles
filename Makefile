# I don't need this, but I keep it just in case network connection is not stable
darwin-set-proxy:
	sudo python3 machines/scripts/darwin_set_proxy.py

# Link all necessary app config files
set-up-config:
	python3 machines/scripts/set_up_config.py

# Ensure system /etc/nix config trusts the current user and uses Tsinghua mirror before first build
setup-nix-mirror:
	python3 machines/scripts/setup_nix_mirror.py

# Dynamic hostname and user detection
# - Defaults to the current host and current user (`id -un`).
# - Override anytime via `make deploy-mac USER=alice HOST=OfficeMac`.
HOST ?= $(shell hostname -s)
TARGET_USER := $(if $(filter command line,$(origin USER)),$(USER),$(shell id -un))

# Export as env vars for Nix (--impure)
export NIX_HOSTNAME = $(HOST)
export NIX_USERNAME = $(TARGET_USER)

# Common flags passed to Nix / darwin-rebuild / home-manager
NIX_FLAGS = --impure --option accept-flake-config true

# Explicitly preserve dynamic env vars across sudo on macOS
DARWIN_SUDO_ENV = NIX_HOSTNAME="$(HOST)" NIX_USERNAME="$(TARGET_USER)" $(if $(NIX_HOME),NIX_HOME="$(NIX_HOME)",)

deploy-mac: setup-nix-mirror set-up-config
	@echo "Deploying macOS for $(TARGET_USER) @ $(HOST)"
	nix build .#darwinConfigurations.mac.system \
		--extra-experimental-features 'nix-command flakes' \
		$(NIX_FLAGS)
	sudo $(DARWIN_SUDO_ENV) ./result/sw/bin/darwin-rebuild switch --flake .#mac $(NIX_FLAGS)
	rm -f ./result

deploy-mac-dry: setup-nix-mirror set-up-config
	@echo "Dry-run macOS for $(TARGET_USER) @ $(HOST)"
	nix build .#darwinConfigurations.mac.system \
		--extra-experimental-features 'nix-command flakes' \
		$(NIX_FLAGS) \
		--dry-run

darwin-debug: setup-nix-mirror set-up-config
	@echo "Debugging macOS for $(TARGET_USER) @ $(HOST)"
	nix build .#darwinConfigurations.mac.system --show-trace --verbose \
		--extra-experimental-features 'nix-command flakes' \
		$(NIX_FLAGS)
	sudo $(DARWIN_SUDO_ENV) ./result/sw/bin/darwin-rebuild switch --flake .#mac --show-trace --verbose $(NIX_FLAGS)

update:
	nix flake update --option accept-flake-config true

update-mac: update
	make deploy-mac

update-linux: update
	make deploy-linux

deploy-linux-dry: set-up-config
	python3 machines/scripts/setup_nix_mirror.py --best-effort
	@echo "Dry-run Linux for $(TARGET_USER)"
	nix build .#homeConfigurations.linux.activationPackage \
		--extra-experimental-features 'nix-command flakes' \
		$(NIX_FLAGS) \
		--dry-run

deploy-linux: set-up-config
	python3 machines/scripts/setup_nix_mirror.py --best-effort
	@echo "Deploying Linux for $(TARGET_USER)"
	home-manager switch --flake .#linux $(NIX_FLAGS)

deploy-router-dry: set-up-config
	python3 machines/scripts/setup_nix_mirror.py --best-effort
	@echo "Dry-run Router for $(TARGET_USER)"
	nix build .#homeConfigurations.router.activationPackage \
		--extra-experimental-features 'nix-command flakes' \
		$(NIX_FLAGS) \
		--dry-run

deploy-router: set-up-config
	python3 machines/scripts/setup_nix_mirror.py --best-effort
	@echo "Deploying Router for $(TARGET_USER)"
	nice -n 19 ionice -c 3 sh -c 'if command -v home-manager >/dev/null 2>&1; then \
		home-manager switch --flake .#router $(NIX_FLAGS) --max-jobs 1 --cores 1; \
	else \
		nix build .#homeConfigurations.router.activationPackage \
			--extra-experimental-features "nix-command flakes" \
			$(NIX_FLAGS) --max-jobs 1 --cores 1 && \
		./result/activate && rm -f ./result; \
	fi'

history:
	nix profile history --profile /nix/var/nix/profiles/system

gc-mac:
	rm -f ./result
	@for p in /nix/var/nix/profiles/system /nix/var/nix/profiles/per-user/root/profile; do \
		if [ -e "$$p" ]; then sudo -H nix --extra-experimental-features nix-command profile wipe-history --profile "$$p"; fi; \
	done
	@for p in "$$HOME/.local/state/nix/profiles/profile" "$$HOME/.local/state/nix/profiles/home-manager" "/nix/var/nix/profiles/per-user/$(TARGET_USER)/profile"; do \
		if [ -e "$$p" ]; then nix --extra-experimental-features nix-command profile wipe-history --profile "$$p"; fi; \
	done
	rm -rf "$${XDG_CACHE_HOME:-$$HOME/.cache}/nix"/tarball-cache* "$${XDG_CACHE_HOME:-$$HOME/.cache}/nix"/eval-cache* "$${XDG_CACHE_HOME:-$$HOME/.cache}/nix"/gitv*
	sudo sh -c 'rm -rf /var/root/.cache/nix/tarball-cache* /var/root/.cache/nix/eval-cache* /var/root/.cache/nix/gitv*'
	sudo -H nix-store --gc --option keep-outputs false --option keep-derivations false
	@if command -v brew >/dev/null 2>&1; then \
		brew cleanup -s --prune=all; \
		brew autoremove; \
	fi

gc-linux:
	rm -f ./result
	@if command -v home-manager >/dev/null 2>&1; then \
		home-manager expire-generations "-0 seconds"; \
	fi
	@for p in "$$HOME/.local/state/nix/profiles/home-manager" "$$HOME/.local/state/nix/profiles/profile" "/nix/var/nix/profiles/per-user/$(TARGET_USER)/home-manager" "/nix/var/nix/profiles/per-user/$(TARGET_USER)/profile"; do \
		if [ -e "$$p" ]; then nix --extra-experimental-features nix-command profile wipe-history --profile "$$p"; fi; \
	done
	rm -rf "$${XDG_CACHE_HOME:-$$HOME/.cache}/nix"/tarball-cache* "$${XDG_CACHE_HOME:-$$HOME/.cache}/nix"/eval-cache* "$${XDG_CACHE_HOME:-$$HOME/.cache}/nix"/gitv*
	nix-store --gc --option keep-outputs false --option keep-derivations false
	nix-store --optimise

gc-router:
	rm -f ./result
	nice -n 19 ionice -c 3 sh -c ' \
		if command -v home-manager >/dev/null 2>&1; then \
			home-manager expire-generations "-0 seconds"; \
		fi; \
		for p in "$$HOME/.local/state/nix/profiles/home-manager" "$$HOME/.local/state/nix/profiles/profile" "/nix/var/nix/profiles/per-user/$(TARGET_USER)/home-manager" "/nix/var/nix/profiles/per-user/$(TARGET_USER)/profile"; do \
			if [ -e "$$p" ]; then nix --extra-experimental-features nix-command profile wipe-history --profile "$$p"; fi; \
		done; \
		rm -rf "$${XDG_CACHE_HOME:-$$HOME/.cache}/nix"/tarball-cache* "$${XDG_CACHE_HOME:-$$HOME/.cache}/nix"/eval-cache* "$${XDG_CACHE_HOME:-$$HOME/.cache}/nix"/gitv*; \
		nix-store --gc --option keep-outputs false --option keep-derivations false \
	'

fmt:
	nix fmt .

.PHONY: clean darwin-set-proxy set-up-config setup-nix-mirror deploy-mac deploy-mac-dry \
	darwin-debug update update-mac update-linux deploy-linux deploy-linux-dry \
	deploy-router deploy-router-dry history gc-mac gc-linux gc-router fmt
clean:
	rm -rf result
