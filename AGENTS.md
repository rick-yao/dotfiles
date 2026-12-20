# Installed CLI Tools & Agent Guidelines

This machine's CLI environment is managed via `chezmoi` + `mise` + `Homebrew` (macOS) / native package manager (Linux).
Reference this file from global or project agent instructions so AI coding agents use the available modern CLI tools effectively.

## Scope Legend

- **All**: Available on macOS, Linux workstations, and lightweight Linux routers (`router` profile).
- **Workstation**: Available on macOS and Linux desktops/servers (`workstation` profile; not on routers).
- **macOS**: macOS workstations only (via Homebrew).
- **Linux**: Linux only.

---

## Preferred Tool Substitutions

Prefer these faster, safer modern tools over legacy UNIX defaults when working interactively or inspecting repos:

| Task | Prefer | Instead of | Useful Non-Interactive Flags |
| --- | --- | --- | --- |
| Code / text search | `rg` (`ripgrep`) | `grep` | `rg --no-heading --line-number` / `rg -l` |
| File discovery | `fd` | `find` | `fd --type f --hidden --exclude .git` |
| JSON query / transform | `jq` | `python -c` / `sed` | `jq -r '...'` |
| Directory listing / tree | `eza` | `ls` / `tree` | `eza --tree --level=2 --color=never` |
| File viewing with line numbers | `bat` | `cat -n` | `bat --paging=never --style=numbers,plain` |
| Disk usage summary | `dust` | `du -sh` | `dust -d 1 --no-colors` |
| Filesystem free space | `duf` | `df -h` | `duf --output mountpoint,size,used,avail,usage` |
| HTTP / API testing | `xh` / `curlie` | verbose `curl` | `xh --print=b GET <url>` (use `curl` in portable scripts) |
| GNU `sed` on macOS | `gsed` | BSD `sed` | `gsed -i 's/foo/bar/g' file` |
| Archive compress / extract | `ouch` / `7zz` | `tar` / `unzip` | `ouch d -y <archive>` / `7zz x <archive>` |
| Shell benchmarking | `hyperfine` | `time` loops | `hyperfine --warmup 3 --runs 10 '<cmd>'` |
| Shell lint & format | `shuck` | manual checks | `shuck check <file>` / `shuck fmt <file>` |
| Python env & packages | `uv` | `pip` / `venv` | `uv run ...` / `uv pip ...` |
| GitHub operations | `gh` | raw API calls | `GH_PAGER=cat gh pr view ...` |

---

## Installed CLI Inventory

### Search, Files & Text

| Command | Scope | Purpose |
| --- | --- | --- |
| `rg` | All | Fast recursive regex search (`.gitignore`-aware) |
| `fd` | All | Fast file/directory finder (`.gitignore`-aware) |
| `jq` | All | JSON processor & query engine |
| `bat` | All | Syntax-highlighted file viewer (`cat` replacement) |
| `eza` | All | Modern `ls` with git status & tree view |
| `tspin` (`tailspin`) | All | Log file highlighter (pipe-friendly) |
| `glow` | Workstation | Terminal Markdown renderer |
| `pandoc` | Workstation | Universal document converter (Markdown/HTML/DOCX/PDF/LaTeX) |
| `gsed` | macOS | GNU `sed` (Linux native `sed` is already GNU) |

### Archives, Media & Documents

| Command | Scope | Purpose |
| --- | --- | --- |
| `ouch` | Workstation | Unified compress/decompress (`zip`, `tar.*`, `7z`, `gz`, `xz`, `zst`, etc.) |
| `7zz` | Workstation | 7-Zip CLI archiver |
| `unzip` | All | Standard ZIP extraction |
| `ffmpeg` / `ffprobe` | Workstation | Audio/video conversion & inspection (Linux Ubuntu/Debian x86_64 may use `/usr/lib/jellyfin-ffmpeg` with Intel VA-API) |
| `magick` (`imagemagick`) | Workstation | Image conversion, resizing, compositing |
| `pdftotext` / `pdfinfo` / `pdftoppm` (`poppler`) | Workstation | PDF text extraction, metadata, and rendering |
| `exiftool` | Workstation | Read/write image, audio, video, and PDF metadata |
| `chafa` | Workstation | Render images as terminal graphics/ANSI art |

### HTTP, Networking & Downloads

| Command | Scope | Purpose |
| --- | --- | --- |
| `xh` | All | Fast, friendly HTTP client (HTTPie-compatible syntax) |
| `curlie` | All | `curl` frontend with HTTPie-like ergonomics |
| `curl` / `wget` | All | Standard HTTP/file transfer |
| `axel` | Workstation | Multi-connection download accelerator |
| `iperf3` | All | Network bandwidth measurement |
| `cloudflared` | macOS | Cloudflare Tunnel CLI |

### Git, Development & Build Tools

| Command | Scope | Purpose |
| --- | --- | --- |
| `git` | All | Version control (workstations use SSH commit signing & `git@github.com:` rewrite) |
| `gh` | Workstation | GitHub CLI (PRs, issues, releases, workflows, API) |
| `hyperfine` | Workstation | Statistical command-line benchmarking |
| `shuck` | Workstation | Fast shell script linter, formatter, and LSP |
| `onefetch` | Workstation | Git repository summary |
| `cmake` | Workstation | C/C++ build system generator |
| `protoc` | Workstation | Protocol Buffers compiler |
| `pkg-config` / `pkgconf` | Workstation | Library compile/link flag lookup |
| `gpg` (`gnupg`) | Workstation | OpenPGP encryption & signing |
| `op` (`1password-cli`) | Workstation | 1Password CLI secret retrieval |
| `swiftformat` / `xcodegen` / `pod` / `fastlane` | macOS | Apple / Swift / iOS build & formatting toolchain |

### Language Runtimes & Tool Managers (`mise`)

All major runtimes are managed by `mise` (shims in `~/.local/share/mise/shims`):

| Stack | Commands | Scope |
| --- | --- | --- |
| Tool & Dotfile Managers | `mise`, `chezmoi` | All |
| JavaScript / TypeScript | `node` (LTS), `pnpm`, `yarn`, `bun`, `deno` | Workstation |
| Python | `python3` (3.14), `uv` | Workstation |
| Go | `go` | Workstation |
| Rust | `rustc`, `cargo`, `rustup`, `rust-analyzer` (with `rust-src`) | Workstation |
| Lua | `lua`, `luarocks` (macOS) | Workstation |

### System & Storage Inspection

| Command | Scope | Purpose |
| --- | --- | --- |
| `dust` | All | Intuitive disk usage tree (`du` replacement) |
| `duf` | All | Disk free space table (`df` replacement) |
| `smartctl` (`smartmontools`) | All | Disk SMART health diagnostics |
| `fastfetch` | Workstation | System/hardware info summary |

---

## Interactive / TUI Tools (Avoid in Non-Interactive Agent Shells)

These tools are installed for human terminal use and require an interactive TTY. **Do not invoke them in non-interactive commands** (unless using an explicit headless/batch mode):

- Editors / Multiplexers / File Managers: `nvim` (only use `nvim --headless ... +qa`), `tmux` (non-interactive subcommands like `tmux ls` are fine), `zellij`, `yazi`
- Git / Docker TUIs: `lazygit`, `lazydocker`
- System Monitors & Interactive Pickers: `btop` (Linux), `htop`, `ncdu`, `gping`, `fzf`, `atuin` (use `atuin search` non-interactively if needed), `zoxide` (`z`), `asciinema`

---

## Agent Execution Rules

1. **Non-interactive output**: Disable pagers and ANSI colors when parsing command output (`--no-pager`, `--paging=never`, `--color=never`, `GH_PAGER=cat`, `jq -r`).
2. **PATH / `mise` shims**: If running in a minimal non-login shell where `~/.local/share/mise/shims` is not on `PATH`, prepend `$HOME/.local/share/mise/shims:$HOME/.local/bin` or invoke via `mise exec -- <cmd>`.
3. **Graceful fallback on `router` / minimal hosts**: Verify `workstation`-only or OS-specific tools with `command -v <tool>` before assuming availability.
4. **Keep portable scripts standard**: Use modern CLIs (`rg`, `fd`, `xh`, `dust`, `ouch`) for ad-hoc exploration and diagnostics, but prefer standard POSIX/`curl`/`tar`/`sed` inside committed scripts meant for arbitrary hosts.
