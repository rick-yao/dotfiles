# Rick's dotfile

Currently this setup is written with Nix Flakes.

## Platforms

- macOS (`darwinConfigurations.mac`)
- Linux desktop/server (`homeConfigurations.linux`)
- Linux lightweight router (`homeConfigurations.router`)

## Project Structure

- `flake.nix`: Flake inputs, dynamic user/host/arch detection, and the 3 deployment targets (`mac`, `linux`, `router`).
- `home-manager/common/`: Shared Home Manager modules & base CLI packages used across all targets.
- `home-manager/profiles/`: Explicit per-target Home Manager compositions (`workstation.nix`, `darwin.nix`, `linux.nix`, `router.nix`).
- `machines/darwin/`: macOS system configuration (`system.nix`, `defaults.nix`, `homebrew.nix`), with optional per-host overrides under `machines/hosts/<HostName>.nix`.
- `machines/scripts/`: Helper scripts for symlinking app configs and proxy setup.
- `config/`: Application config files.

## How to use

### Platform Prerequisite

- nix -- recommend Determinate / Lix installer `curl -sSf -L https://install.lix.systems/lix | sh -s -- install`

#### For MacOS

Optional:
- 1password -- I use 1password to sync my ssh keys

#### For Linux

- [Standalone Home manager](https://nix-community.github.io/home-manager/index.xhtml#sec-flakes-standalone)
- make --- install via `sudo apt-get install make`

### Deploy

The `Makefile` automatically detects the current username (`id -un`), hostname (`hostname -s`), and CPU architecture. On a fresh multi-user Nix machine, it also automatically ensures `/etc/nix/` trusts the current user and prioritizes the Tsinghua mirror before the first build (one-time `sudo`, skipped automatically once configured; can also be run manually via `make setup-nix-mirror`).

#### macOS

```bash
make deploy-mac
```

Override user or host if needed (works on any Mac without requiring a matching host file; add `machines/hosts/<HostName>.nix` only if a specific Mac needs overrides):

```bash
make deploy-mac USER=alice
make deploy-mac HOST=OfficeMac
```

**Note:** You may need to logout and login for some macOS settings to take full effect.

#### Linux

```bash
make deploy-linux
```

#### Linux Router (lightweight)

```bash
make deploy-router
```

## Inspired By

This project is heavily inspired by following repo:

1. [mitchellh/nixos-config](https://github.com/mitchellh/nixos-config)
2. [ryan4yin/nix-darwin-kickstarter](https://github.com/ryan4yin/nix-darwin-kickstarter)
3. [ryan4yin/nixos-and-flakes-book](https://github.com/ryan4yin/nixos-and-flakes-book)
