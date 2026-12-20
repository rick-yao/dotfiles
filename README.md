# Rick's Dotfiles

基于 **chezmoi + mise + Homebrew (Brewfile)** 的轻量级跨平台开发环境配置。零守护进程、无需 Nix 或 root 前置依赖，一套仓库覆盖 **macOS（Apple Silicon / Intel）**、**Linux 桌面 / 服务器（含无 root 环境与容器）** 与 **低配 Linux 路由器 / OpenWrt**。

## 架构设计

按关注点彻底正交拆解，每一层只用最专一、零重型依赖的工具：

| 层次 | 承载工具 | 职责 |
| --- | --- | --- |
| **配置模板、软链、插件与钩子** | **chezmoi** | 多端条件模板、动态 `workingTree` 热编辑软链、Zsh 插件与 `tmux/tpm` 外部资源管理、幂等变更脚本 |
| **跨平台 CLI 与语言运行时** | **mise** | 统一管理三端核心 CLI（Aqua / GitHub Releases 预编译二进制）、长尾工具（`shuck`、`ouch`、`tailspin`、`asciinema`）及语言运行时（Node / pnpm / yarn / Bun / Deno / Python / uv / Go / Rust） |
| **macOS GUI 与系统偏好** | **原生 Brewfile + defaults 脚本** | `brew bundle install --no-upgrade` + `brew bundle cleanup --force --zap --formula --cask --tap` 管理 Taps / Formulae / Casks；幂等脚本配置 Dock / Finder / NSGlobalDomain 与 TouchID / WatchID sudo |
| **Linux 原生工具与硬件加速** | **系统包管理器 / jellyfin-ffmpeg / mise conda** | 支持 `apt` / `dnf` / `pacman` / `apk` / `opkg`（无 root 自动安全跳过）；支持 `jellyfin`（Ubuntu/Debian Intel VA-API）、`mise-conda`（跨发行版无 root）与 `system` 三种 FFmpeg 方案 |

## 支持档位（Profile）

`chezmoi` 会自动识别当前操作系统（`darwin` / `linux`）与 CPU 架构（`arm64` / `amd64`），因此只需按机器定位选择档位：

| Profile | 适用场景 | 包含内容 |
| --- | --- | --- |
| `workstation`（macOS） | macOS 工作站（Apple Silicon / Intel） | `mise`（20 核心 CLI + 全部语言运行时与开发工具）+ `Brewfile`（31 个 GUI Casks + 6 个 Taps + macOS / C 库公式）+ macOS 系统偏好脚本 |
| `workstation`（Linux） | Linux 桌面 / 服务器（x86_64 / ARM64，兼容无 root） | 普通用户装完整 `mise`（21 核心 CLI（含 `btop`）+ 语言运行时 + `1password` + 可选 `conda:ffmpeg`）+ 发行版原生包（可选 `jellyfin-ffmpeg` Intel VA-API）；有 `sudo` 时默认顺带为 `root` 独立部署轻量 `router` 档位（20 核心 CLI（不含 `neovim`）+ Zsh/Vim/Tmux） |
| `router`（Linux） | 低配路由器 / 轻量 VPS / OpenWrt | 仅安装 `mise` 21 个核心预编译/静态 CLI（`MISE_JOBS=1`、`nice`/`ionice` 低优先级）+ 极简基础工具；不含重型语言运行时、Cargo 镜像与 Git SSH 签名；普通用户部署且有 `sudo` 时同样顺带为 `root` 部署 `router` 档位，直接以 `root` 运行则固定采用 `router` 档位 |

## 目录结构

```text
.
├── .chezmoiroot                                   # 指定 chezmoi 源目录为 home/
├── bootstrap.sh                                   # 零依赖一键冷启动脚本（自动安装 chezmoi + mise 并部署）
├── try-shell.sh                                   # 零侵入隔离预览脚本（生成 ~/.local/bin/zsh-new，不改真实 $HOME）
├── Makefile                                       # 统一部署、预览、升级、自更新、清理与体检入口
├── config/                                        # 原生应用配置（由 chezmoi 动态软链到 ~/.config，修改即生效）
│   ├── nvim/                                      # git submodule (rick-yao/rick.nvim)
│   ├── zsh/custom.zsh                             # 热编辑 Zsh 别名与函数（含 sdot / neovim-restore / gw / performace_test）
│   ├── tmux/tmux.conf                             # Tmux 配置（tpm 由 chezmoi externals 自动拉取）
│   ├── starship/starship.toml                     # Starship 配置（已禁用耗时的 swift 模块）
│   ├── yazi/ atuin/ bat/ dust/ vim/ pip/ npm/     # 跨平台应用配置
│   ├── ssh/sshconfig                              # 附加 SSH Host 配置（由 ~/.ssh/config 引入）
│   ├── my_scripts/                                # 自定义可执行脚本（clean_up / rrm / rssh / setup_nvim_security.py）
│   └── alacritty/ ghostty/ kitty/                 # macOS 专属 GUI 配置（Linux 自动忽略）
├── home/                                          # chezmoi 源状态目录
│   ├── .chezmoi.toml.tmpl                         # 首次 init 交互式配置与 sourceDir 持久化（支持环境变量无交互覆盖）
│   ├── .chezmoiexternal.toml.tmpl                 # 自动拉取 4 个 Zsh 插件与 tmux tpm（7 天自动刷新）
│   ├── .chezmoiignore                             # 按 OS / profile 过滤平台互斥目标
│   ├── dot_zshenv.tmpl                            # XDG / ZDOTDIR / 静态 Homebrew / mise shims / Android SDK / API_KEYS
│   ├── dot_cargo/config.toml.tmpl                 # Rust crates.io rsproxy 稀疏索引镜像（仅 workstation）
│   ├── private_dot_ssh/private_config.tmpl        # ~/.ssh/config（自动保证 700/600 权限）
│   ├── dot_local/bin/executable_refresh-zsh-cache.tmpl  # 预编译并 zcompile 全部 Zsh init 脚本与插件
│   ├── dot_config/
│   │   ├── Brewfile.tmpl                          # macOS Homebrew 声明式清单
│   │   ├── git/                                   # Git 配置（workstation 自动开启 SSH 签名与 GitHub SSH 改写）
│   │   ├── mise/config.toml.tmpl                  # 跨平台工具与运行时声明（支持清华 conda-forge / rsproxy 镜像）
│   │   └── zsh/dot_zshrc.tmpl                     # 24h compinit 缓存 + 零 fork 预编译 init + 4 插件加载
│   └── .chezmoiscripts/
│       ├── run_onchange_before_10-migrate-legacy.sh.tmpl # 清理旧 ~/.gitconfig 并迁移 ~/.config/zsh-nix/.zsh_history
│       ├── run_onchange_after_10-macos-defaults.sh.tmpl  # macOS 系统偏好 + TouchID/WatchID sudo_local
│       ├── run_onchange_after_20-brew-bundle.sh.tmpl     # macOS brew bundle install --no-upgrade + cleanup
│       ├── run_onchange_after_25-linux-packages.sh.tmpl  # Linux 发行版原生包与 jellyfin-ffmpeg（无 root 自动跳过）
│       ├── run_onchange_after_30-mise-install.sh.tmpl    # 自动 mise trust 并安装全部声明工具
│       ├── run_onchange_after_40-zsh-cache.sh.tmpl       # 工具变更后自动刷新 Zsh 预编译缓存
│       └── run_onchange_after_50-linux-root-router.sh.tmpl # Linux 非 root 环境下自动为 root 部署轻量 router 档位（无 sudo 安全跳过）
└── .github/workflows/update.yaml                  # 校验 6 组平台模板/TOML/脚本 + 每日自动更新 nvim 子模块
```

## 快速开始

### 1. 克隆仓库

```bash
git clone --recurse-submodules https://github.com/rick-yao/dotfiles.git ~/dotfiles
cd ~/dotfiles
```

### 2. 部署方式

#### 方式 A：直接部署（推荐）

```bash
# macOS / Linux 桌面与服务器（workstation）
make deploy

# 低配 Linux 路由器 / OpenWrt / 轻量 VPS（router）
make deploy-router

# 干跑预览变更（不改任何文件）
make deploy-dry
make deploy-router-dry
```

#### 方式 B：交互式引导或无交互参数部署

```bash
# 交互式逐步选择所有选项
./bootstrap.sh

# 无交互一行指定（适合新 Linux 服务器或自动化脚本）
./bootstrap.sh --profile workstation --ffmpeg jellyfin --mirrors
./bootstrap.sh --profile workstation --ffmpeg mise-conda --no-mirrors --no-root-router
./bootstrap.sh --profile router
```

> **Linux `root` 行为说明（macOS 不受影响）**：
> - 普通用户在 Linux 上部署（无论 `workstation` 还是 `router`），在可用 `sudo` 时默认会顺带把 `root` 的环境也按 `router` 档位装好（含 `rg`、`jq`、`fd`、`bat`、`eza`、`tmux`、`yazi`、`starship` 等 20 个核心 CLI 与 Zsh/Vim 配置，不装 `neovim` 与重型语言运行时），且会在 `/root/.local/share/chezmoi` 落地一份 `root:root` 只读快照，避免 `root` 软链指向普通用户可写目录。
> - 无 `sudo` 的受限容器/服务器会自动跳过；也可通过 `--no-root-router` 关闭。
> - 直接以 `root` 身份在 Linux 上运行 `bootstrap.sh` 或 `make deploy` 时，固定只装 `router` 档位。
> - 如需让 `sudo -i` / `su -` 默认进入 Zsh，可按需执行：`sudo chsh -s "$(command -v zsh)" root`。

#### 方式 C：零侵入隔离试运行（不影响现有 `$HOME`）

如果想在不修改现有 `~/.zshenv`、`~/.config/*`、Homebrew 或旧 Nix 环境的前提下先试用新 Zsh：

```bash
make try-shell                  # 完整 workstation 预览并进入 zsh-new
./try-shell.sh --profile router # 仅装 21 个核心 CLI 快速预览

~/.local/bin/zsh-new            # 之后随时进入隔离的新 Zsh（exit 即退回原环境）
make clean-preview              # 清理预览环境与 zsh-new
```

### 3. 首次配置项说明

首次 `chezmoi init` 会生成 `~/.config/chezmoi/chezmoi.toml` 并记住以下选项（后续可用 `make reconfigure` 重新修改，也可通过对应环境变量无交互覆盖）：

| 配置项 | 环境变量 | 可选值 / 说明 |
| --- | --- | --- |
| `profile` | `DOTFILES_PROFILE` | `workstation`（默认）/ `router` |
| `use_mirrors` | `DOTFILES_USE_MIRRORS` | `true`（默认）/ `false`。开启后启用 Cargo/Rustup `rsproxy.cn`、conda-forge 清华源（注：Homebrew 7 因 OCI `bottle_manifest` 机制固定走官方上游；pip / npm 镜像在 `config/` 中独立配置） |
| `git_name` / `git_email` | `DOTFILES_GIT_NAME` / `DOTFILES_GIT_EMAIL` | Git 全局提交身份（`~/work/` 下会自动通过 `includeIf` 加载 `~/work/.gitconfig`） |
| `linux_ffmpeg` | `DOTFILES_LINUX_FFMPEG` | 仅 Linux workstation：`jellyfin`（Debian/Ubuntu x86_64 默认，含最新 Intel VA-API/QSV 驱动）、`mise-conda`（跨发行版无 root）、`system`（发行版原生）、`none` |
| `linux_root_router` | `DOTFILES_LINUX_ROOT_ROUTER` | 仅 Linux 非 root：`true`（默认，顺带为 `root` 独立安装轻量 `router` 档位）/ `false` |
| `macos_defaults` / `macos_brew` | `DOTFILES_MACOS_DEFAULTS` / `DOTFILES_MACOS_BREW` | 仅 macOS：是否执行系统偏好脚本与 Homebrew Brewfile 同步 |

## 日常使用与软件升级

### 修改配置

- **热编辑配置（`config/` 下所有文件）**：直接编辑 `~/.config/nvim`、`~/.config/yazi`、`~/.config/zsh/custom.zsh`、`~/.config/starship.toml` 等，**立即生效，无需 `apply`**。
- **修改声明清单或模板（`home/` 下文件）**：编辑 [home/dot_config/mise/config.toml.tmpl](home/dot_config/mise/config.toml.tmpl) 或 [home/dot_config/Brewfile.tmpl](home/dot_config/Brewfile.tmpl) 后执行：
  ```bash
  make diff    # 预览变更（已自动忽略第三方插件源码 diff）
  make apply   # 应用变更并自动触发对应安装脚本
  ```
  > `chezmoi apply` 触发的 Homebrew 同步带有 `--no-upgrade`，只会补装新增包，不会顺带升级已安装的 Chrome / VSCode / Claude 等大型 GUI 应用。

### 升级软件

- **只升级某一个软件**：
  ```bash
  # mise 管理的 CLI 或语言运行时
  mise outdated
  mise upgrade neovim
  mise upgrade github:ewhauser/shuck
  mise upgrade rust

  # macOS Homebrew 管理的公式或 GUI Cask
  brew outdated
  brew upgrade ffmpeg
  brew upgrade --cask ghostty

  # Linux 原生包（以 Debian/Ubuntu 为例）
  sudo apt update && sudo apt install --only-upgrade jellyfin-ffmpeg7
  ```
  > 若升级了 `starship` / `atuin` / `zoxide` / `fzf` / `mise`，可顺手执行 `make refresh-cache` 刷新预编译缓存。如需锁定某个工具不跟随升级，在 `mise/config.toml.tmpl` 中把 `"latest"` 改为具体版本号即可。

- **一键全量升级与自更新**：
  ```bash
  make upgrade-tools   # 升级全部 mise 工具 + macOS Homebrew 包并同步 Brewfile
  make self-upgrade    # 升级 chezmoi 与 mise 自身，并刷新 Zsh 缓存
  make update          # git pull + 更新子模块 + 刷新 Zsh 插件/tpm + upgrade-tools + refresh-cache
  sdot                 # Zsh 函数：同步 dotfiles & nvim 子模块 + chezmoi apply + 还原 lazy-lock.json
  ```

## 常用 Makefile 命令速查

| 命令 | 说明 |
| --- | --- |
| `make deploy` / `make deploy-dry` | 部署 / 干跑 `workstation` 配置（自动识别 macOS / Linux） |
| `make deploy-router` / `make deploy-router-dry` | 部署 / 干跑轻量 `router` 配置（Linux 非 root 默认顺带为 `root` 部署 `router`） |
| `make deploy-root` | 仅 Linux：手动同步并为 `root` 部署轻量 `router` 配置 |
| `make bootstrap` | 交互式引导初始化与部署 |
| `make try-shell` / `make clean-preview` | 构建并进入 / 清理零侵入隔离预览入口 `zsh-new` |
| `make diff` / `make apply` | 预览 / 应用 `chezmoi` 变更 |
| `make reconfigure` | 重新执行交互式机器配置（切换 profile / 镜像 / FFmpeg 方案） |
| `make update` | 全量同步仓库、子模块、外部插件并升级全部工具 |
| `make upgrade-tools` | 升级所有 `mise` 工具与（macOS）Homebrew 包 |
| `make self-upgrade` | 升级 `chezmoi` 与 `mise` 自身并刷新 Zsh 缓存 |
| `make refresh-cache` | 手动重建并字节码编译 Zsh 启动缓存 |
| `make gc` | 清理未使用的 `mise` 版本/缓存与 Homebrew 缓存/孤儿依赖 |
| `make doctor` | 运行 `chezmoi doctor` 与 `mise doctor` 体检 |

## Zsh 启动性能优化

脱离 Nix 后在 Apple Silicon macOS 上实测 `hyperfine 'zsh -i -c exit'` 稳定在 **~45 ms / ~5.6 MiB**（快于原 Nix 方案）：

- **24 小时 `compinit` 缓存 + `zcompile`**：纯 Zsh `zsh/stat` 校验 `.zshrc` 修改时间，并将 `.zcompdump` 编译为 `.zwc` 字节码（单 `compinit -C` 从 ~15 ms 降至 ~2.7 ms）；
- **零 fork 预编译与字节码化**：`refresh-zsh-cache` 预生成并 `zcompile` 全部初始化脚本（`mise`、`zoxide`、`fzf`、`atuin` 纯 Zsh UUIDv7 补丁、`starship` 静态 `PROMPT2`）及 4 个 Zsh 插件；
- **惰性 `mise` 激活**：裁剪了 `mise activate zsh` 启动期同步 `_mise_hook --force` 与硬编码 `PATH`，全局工具直接走 `~/.zshenv` 中的 `mise/shims`，切入项目目录时由 `chpwd` 钩子动态切换版本；
- **热编辑自动失效**：`~/.config/starship.toml` 修改后，下次启动 Zsh 会通过纯 Zsh `zstat` 自动重编译 `starship.zsh`；
- **静态 Homebrew 环境**：按 `arm64` (`/opt/homebrew`) / `amd64` (`/usr/local`) 动态生成，免去启动期 `brew shellenv` 子进程，且保持 `FPATH` 非导出避免嵌套 Shell 冲突。

## 从旧 Nix 环境迁移说明

- **平滑迁移**：首次运行 `chezmoi apply` 会自动清理可能遮蔽 `~/.config/git/config` 的旧 `~/.gitconfig`，并自动将 `~/.config/zsh-nix/.zsh_history` 迁移到 `~/.config/zsh/.zsh_history`。
- **`nix-homebrew` 过渡兼容**：`dot_zshenv.tmpl` 会自动检测 `/opt/homebrew/Library/.homebrew-is-managed-by-nix`；后续决定彻底卸载 Nix / `/nix` 前，重新执行一次 Homebrew 官方安装脚本即可将 `/opt/homebrew/Library/Homebrew` 无损切回原生 Git 仓库（保留所有已安装的 `Cellar` 与 `Caskroom`）。

## 自动校验与更新 CI

[.github/workflows/update.yaml](.github/workflows/update.yaml) 提供两项自动化保障：
1. **全平台校验（`push` / `pull_request` / 定时任务前）**：在 CI 中使用 `chezmoi` 渲染 6 组目标组合（`mac-arm64`、`mac-amd64`、`linux-jellyfin`、`linux-conda`、`router-arm64`、`linux-root-router`），逐一校验 `mise.toml` / `cargo/config.toml` 的 TOML 合法性与所有渲染后 Bash 脚本的语法。
2. **自动同步 Neovim 子模块**：每日 UTC 17:00（或由 `rick.nvim` 触发 `neovim-deps-updated` 事件）自动更新 `config/nvim` 子模块并推送至 `main`。
