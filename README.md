# Rick's Dotfiles

基于 **chezmoi + mise + Homebrew (Brewfile)** 的轻量级跨平台开发环境配置。零守护进程、无需 Nix/root 前置依赖，一套仓库覆盖 **macOS（Apple Silicon / Intel）**、**Linux 桌面/服务器（含无 root 环境）** 与 **低配 Linux 路由器 / OpenWrt**。

## 架构设计

将关注点彻底正交拆解，每个层面只用最专一、零重型依赖的工具：

| 层次 | 承载工具 | 职责 |
| --- | --- | --- |
| **配置模板、软链、插件与生命周期** | **chezmoi** | 多端条件模板、热编辑软链（`workingTree`）、Zsh 插件与 `tpm` 外部资源管理、变更钩子脚本 |
| **跨平台 CLI 与语言运行时** | **mise** | 统一管理三端核心 CLI（Aqua / GitHub Releases 预编译二进制）、长尾工具（`shuck`、`ouch`、`tailspin`）及语言运行时（Node/Python/uv/Go/Rust/Deno/Bun） |
| **macOS GUI 与系统偏好** | **原生 Brewfile + defaults 脚本** | `brew bundle install` + `brew bundle cleanup --force --zap` 声明式管理 taps/brews/casks；幂等脚本管理 Dock/Finder/NSGlobalDomain 与 TouchID/WatchID sudo |
| **Linux 原生工具与硬件加速** | **distro 包管理器 / jellyfin-ffmpeg / mise conda** | 按发行版与机器选择 `jellyfin`（Ubuntu/Debian Intel VA-API）、`mise-conda`（跨发行版无 root）或 `system` |

## 支持档位

| Profile | 适用场景 | 构成方式 |
| --- | --- | --- |
| `workstation` (macOS) | macOS 工作站（Apple Silicon / Intel） | `mise`（核心 CLI + 全部语言运行时与开发工具）+ `Brewfile`（GUI Casks + macOS/C 库公式）+ macOS 系统偏好脚本 |
| `workstation` (Linux) | Linux 桌面 / 服务器（x86_64 / ARM64，兼容无 root） | `mise`（核心 CLI + 语言运行时 + 可选 `conda:ffmpeg`）+ 发行版原生包（可选 `jellyfin-ffmpeg` Intel VA-API） |
| `router` (Linux) | 低配路由器 / 轻量 VPS / OpenWrt | 仅安装 `mise` 20+ 核心静态/预编译 CLI（单并发、低 I/O 优先级）+ 极简基础工具，无重型运行时与 Git SSH 签名 |

## 目录结构

```text
.
├── .chezmoiroot                          # 指定 chezmoi 源目录为 home/
├── bootstrap.sh                          # 零依赖一键冷启动脚本（自动安装 chezmoi + mise 并应用）
├── Makefile                              # 常用部署、更新、清理与体检命令封装
├── config/                               # 原生应用配置（由 chezmoi 动态软链到 ~/.config，支持直接热编辑）
│   ├── nvim/                             # git submodule (rick-yao/rick.nvim)
│   ├── zsh/custom.zsh                    # 热编辑 Zsh 别名与函数
│   ├── tmux/tmux.conf                    # Tmux 配置（tpm 由 chezmoi externals 管理）
│   ├── yazi/ atuin/ bat/ dust/ starship/ # 跨平台 CLI 配置
│   └── alacritty/ ghostty/ kitty/ skhd/ yabai/ # macOS 专属 GUI 配置（Linux 自动忽略）
├── home/                                 # chezmoi 源状态目录
│   ├── .chezmoi.toml.tmpl                # 首次 init 交互式配置（支持环境变量无交互覆盖）
│   ├── .chezmoiexternal.toml.tmpl        # 自动拉取 Zsh 插件（fzf-tab 等）与 tmux tpm
│   ├── .chezmoiignore                    # 按平台 / profile 过滤不需要的目标文件
│   ├── dot_zshenv.tmpl                   # XDG / ZDOTDIR / 静态 Homebrew / mise shims / 镜像变量
│   ├── dot_config/
│   │   ├── Brewfile.tmpl                 # macOS Homebrew 声明清单
│   │   ├── git/                          # Git 配置（workstation 自动开启 SSH 签名与 GitHub SSH 改写）
│   │   ├── mise/config.toml.tmpl         # 跨平台工具与运行时声明（支持清华 conda / rsproxy 镜像）
│   │   └── zsh/dot_zshrc.tmpl            # 24h compinit 缓存 + 零 fork 预编译 init 缓存
│   ├── dot_local/bin/executable_refresh-zsh-cache.tmpl # 生成 mise/zoxide/fzf/atuin(UUIDv7)/starship 缓存
│   └── .chezmoiscripts/                  # 幂等变更脚本（macOS defaults / brew bundle / Linux 包 / mise / zsh 缓存）
└── .github/workflows/update.yaml         # 校验全平台模板/TOML/脚本 + 每日更新 nvim 子模块
```

## 快速开始

### 1. 克隆并一键部署

```bash
git clone --recurse-submodules https://github.com/rick-yao/dotfiles.git ~/dotfiles
cd ~/dotfiles
./bootstrap.sh
```

首次运行会自动安装 `chezmoi` 与 `mise` 到 `~/.local/bin`（无需 root），并引导选择：
- **Machine profile**：`workstation` 或 `router`
- **China mirrors**：是否开启国内镜像（rsproxy / 清华 Homebrew & conda-forge）
- **Linux FFmpeg provider**（仅 Linux workstation）：
  - `jellyfin`：Debian/Ubuntu 官方 `jellyfin-ffmpeg`（含最新 Intel VA-API / QSV 驱动）
  - `mise-conda`：通过 `mise` 的 `conda-forge` 后端安装最新 FFmpeg（跨发行版、无需 root）
  - `system`：发行版原生 `ffmpeg`（推荐 Arch / Fedora / Tumbleweed）
  - `none`：不管理 FFmpeg

### 2. 无交互 / 指定档位部署

```bash
# macOS / Linux 工作站
make deploy
# 干跑预览变更
make deploy-dry

# 低配路由器 / 轻量 VPS
make deploy-router

# 指定 Linux FFmpeg 方案与关闭镜像
./bootstrap.sh --profile workstation --ffmpeg mise-conda --no-mirrors
```

## 常用命令速查

| 命令 | 说明 |
| --- | --- |
| `make deploy` / `make deploy-dry` | 部署 / 干跑工作站配置 |
| `make deploy-router` / `make deploy-router-dry` | 部署 / 干跑轻量路由配置 |
| `make diff` / `make apply` | 预览 / 应用 `chezmoi` 变更 |
| `make reconfigure` | 重新执行交互式机器配置（切换 profile / 镜像 / FFmpeg 方案） |
| `make update` | 拉取仓库与子模块、更新插件、升级工具并刷新 Zsh 缓存 |
| `make upgrade-tools` | 升级 `mise` 工具与（macOS）Homebrew 包 |
| `make self-upgrade` | 升级 `chezmoi` 与 `mise` 自身，并刷新 Zsh 启动缓存 |
| `make refresh-cache` | 手动重建 Zsh 预编译启动缓存（`starship.toml` 修改后会自动触发） |
| `make gc` | 清理未使用的 `mise` 版本/缓存与 Homebrew 缓存 |
| `make doctor` | 运行 `chezmoi doctor` 与 `mise doctor` 体检 |

## Zsh 启动性能优化

脱离 Nix 后依然保留全部零 fork 启动优化：
- **24 小时 `compinit` 缓存**：通过纯 Zsh `zsh/stat` 校验 `.zshrc` 修改时间，无子进程开销；
- **工具初始化脚本预编译**：`refresh-zsh-cache` 将 `mise`、`zoxide`、`fzf`、`atuin`（替换为纯 Zsh UUIDv7，免去 `$(atuin uuid)` fork）、`starship`（静态化 `PROMPT2`）预生成至 `~/.cache/zsh/init/`；
- **热编辑自动失效**：在 `~/.config/starship.toml` 被修改后，下一次打开 Zsh 时通过纯 Zsh `zstat` 自动刷新 `starship.zsh` 缓存；
- **静态 Homebrew 环境**：按 Apple Silicon (`/opt/homebrew`) / Intel (`/usr/local`) 动态生成，免去每次启动执行 `brew shellenv`。
