# Rick's Dotfiles

基于 **Nix Flakes** 管理的跨平台开发环境配置，采用**显式模块组合 + 全动态运行时身份**架构，不写死用户名、主机名或 CPU 架构，开箱适配 macOS、Linux 服务器/桌面与低配路由器。

## 支持目标

| Flake 目标 | 适用场景 | 构成方式 |
| --- | --- | --- |
| `darwinConfigurations.mac` | macOS（Apple Silicon / Intel） | `nix-darwin`（系统偏好 + `nix-homebrew`）+ 内嵌 Home Manager（`common` + `workstation`） |
| `homeConfigurations.linux` | Linux 桌面 / 服务器（x86_64 / ARM64） | 独立 Home Manager（`common` + `workstation` + Linux 专属工具 / x86_64 VA-API） |
| `homeConfigurations.router` | Linux 轻量路由 / 低配设备 | 独立 Home Manager（仅 `common` 基础层 + `yazi-unwrapped` + `ncdu`，不含重型开发包与 git SSH 签名） |

## 项目架构

```text
.
├── flake.nix                        # Flake 输入、动态身份/架构解析、mkDarwin & mkHome 构建器
├── Makefile                         # 统一部署、镜像源初始化、更新、格式化与垃圾回收入口
├── machines/
│   ├── darwin/                      # macOS 系统级配置（所有 Mac 通用）
│   │   ├── default.nix              # 显式组合 + 可选加载 machines/hosts/<HostName>.nix
│   │   ├── system.nix               # 主机名、用户、TouchID/WatchID、系统 zsh、nix.enable = false
│   │   ├── defaults.nix             # Dock / Finder / 键鼠 / NSGlobalDomain 等系统偏好
│   │   └── homebrew.nix             # nix-homebrew 与 taps / brews / casks 清单
│   └── scripts/
│       ├── setup_nix_mirror.py      # 幂等配置系统 /etc/nix 清华镜像源与 trusted-users 并重启 daemon
│       ├── set_up_config.py         # 将 config/ 软链到 ~/.config（按平台区分 GUI 配置）
│       ├── darwin_set_proxy.py      # （备用）为 macOS nix-daemon 写入本地代理
│       └── logger.py                # 脚本彩色日志工具
├── home-manager/
│   ├── common/                      # 三端共享基础层（无平台/档位条件判断）
│   │   ├── default.nix              # 显式导入下列基础模块与用户身份
│   │   ├── packages.nix             # 23 个核心 CLI 工具（三端共享）
│   │   ├── core.nix                 # eza / yazi / fzf
│   │   ├── git.nix                  # 基础 git 配置
│   │   ├── ssh.nix                  # SSH 基础配置与 ~/.config/ssh/sshconfig 引入
│   │   ├── zsh.nix                  # Zsh、compinit 缓存、zoxide 预编译、fnm 懒加载、fzf-tab
│   │   ├── atuin.nix                # Atuin 历史记录与纯 Zsh UUIDv7 预编译启动加速
│   │   └── starship.nix             # Starship 提示符编译期预生成 init 脚本
│   └── profiles/                    # 显式环境组合层（打开即见各平台全部差异）
│       ├── workstation.nix          # macOS 与完整 Linux 共享：重型开发包 + git SSH 签名/URL 改写
│       ├── darwin.nix               # common + workstation
│       ├── linux.nix                # common + workstation + Linux 专属包 + x86_64 Intel VA-API
│       └── router.nix               # common + yazi-unwrapped + ncdu
├── config/                          # 各应用的原生配置文件（含 nvim / tpm git submodules）
└── .github/workflows/update.yaml    # 自动更新 config/nvim submodule 与 flake.lock 并提 PR
```

### 设计要点

- **显式组合，零黑盒扫描**：所有模块都通过清晰的 `imports = [ ... ]` 拼装，去掉了动态扫目录与散落在公共模块里的平台/档位分支。
- **全动态身份与架构（`--impure`）**：
  - **用户名**：自动按 `NIX_USERNAME` → `SUDO_USER` → `USER` 解析（支持 `make ... USER=xxx` 手动覆盖；纯求值时兜底为 `rick`）。
  - **家目录**：优先 `NIX_HOME`，同平台非 `sudo` 下复用 `$HOME`，否则按系统规则推导（macOS `/Users/<user>`、Linux `root` 为 `/root`、其他 Linux `/home/<user>`）。
  - **macOS 主机名**：`Makefile` 自动获取 `hostname -s` 并显式透传给 `sudo`；未传入 `NIX_HOSTNAME` 时不修改主机名。任意主机名的 Mac 均可直接部署，仅在需要针对单台 Mac 做差异配置时才新建 `machines/hosts/<HostName>.nix`。
  - **CPU 架构**：根据 `builtins.currentSystem` 自动适配 `aarch64/x86_64`。
- **新机器首次即走国内镜像源**：
  - Nix 本体由系统安装器（Determinate Nix / Lix）托管，Home Manager 不再覆盖 `nix.package`。
  - 部署前自动执行 `setup_nix_mirror.py`：若系统 `/etc/nix/` 已配置清华源及 `trusted-users`（含 `root` 与当前用户）则直接秒过不触发 `sudo`；否则自动申请一次 `sudo` 写入 `/etc/nix/nix.custom.conf`（Determinate Nix）或 `/etc/nix/nix.conf`（Lix / 官方 Nix）并重启对应 daemon（兼容 macOS `systems.determinate.nix-daemon` / `org.nixos.nix-daemon` 与 Linux `determinate-nixd.service` / `nix-daemon.service`）。
  - 所有部署命令均附带 `--option accept-flake-config true`，免去首次交互确认。

## 快速开始

### 1. 前置条件

1. 克隆仓库（包含 `nvim` 与 `tpm` 子模块）：
   ```bash
   git clone --recurse-submodules https://github.com/rick-yao/dotfiles.git ~/dotfiles
   cd ~/dotfiles
   ```
2. 安装 Nix（推荐 Determinate Nix 或 Lix 安装器）：
   ```bash
   curl -sSf -L https://install.lix.systems/lix | sh -s -- install
   ```
3. 平台补充依赖：
   - **macOS（可选）**：1Password（用于同步 SSH 密钥）
   - **Linux**：安装 `make`（如 `sudo apt-get install make`）及 [Standalone Home Manager](https://nix-community.github.io/home-manager/index.xhtml#sec-flakes-standalone)（`deploy-router` 支持在未安装 `home-manager` CLI 时自动回退为 `nix build` + `./result/activate`）

### 2. 部署

#### macOS

```bash
make deploy-mac
```

支持按需覆盖目标用户、主机名或家目录：

```bash
make deploy-mac USER=alice
make deploy-mac HOST=OfficeMac
make deploy-mac NIX_HOME=/custom/home
```

> **提示**：部分 macOS 系统偏好设置需要注销并重新登录后才会完全生效。

#### Linux（桌面 / 服务器）

```bash
make deploy-linux
```

#### Linux 路由（轻量版）

```bash
make deploy-router
```

## 常用命令速查

| 命令 | 说明 |
| --- | --- |
| `make deploy-mac` / `make deploy-mac-dry` | 部署 / 干跑 macOS 配置 |
| `make darwin-debug` | 带 `--show-trace --verbose` 调试构建与切换 macOS |
| `make deploy-linux` / `make deploy-linux-dry` | 部署 / 干跑 Linux 完整版 Home Manager |
| `make deploy-router` / `make deploy-router-dry` | 低优先级（`nice` + `ionice`、单核）部署 / 干跑轻量路由版 |
| `make setup-nix-mirror` | 手动检查并配置系统级清华镜像源与 `trusted-users` |
| `make set-up-config` | 手动将 `config/` 软链到 `~/.config` |
| `make update` | 更新 `flake.lock` |
| `make update-mac` / `make update-linux` | 更新 `flake.lock` 并立即部署 |
| `make gc-mac` | 清理 macOS 旧 generation、Nix 缓存、无用 store 及 Homebrew 缓存/孤儿依赖 |
| `make gc-linux` | 清理 Linux 旧 generation、Nix 缓存、无用 store 并执行 `nix-store --optimise` |
| `make gc-router` | 低优先级清理路由端旧 generation、Nix 缓存与无用 store（跳过 `--optimise`） |
| `make history` | 查看 macOS 系统 profile 历史版本 |
| `make fmt` | 使用 `alejandra` 格式化所有 Nix 文件 |
| `make clean` | 删除残余的 `./result` 软链接 |
| `make darwin-set-proxy` | （备用）为 macOS `nix-daemon` plist 写入本地代理环境变量 |

## 自动更新 CI

仓库配置了 [.github/workflows/update.yaml](.github/workflows/update.yaml)，支持每日定时任务（UTC 17:00）、手动触发（`workflow_dispatch`）或由外部 `neovim-deps-updated` 事件触发：自动更新 `config/nvim` 子模块与 `flake.lock`，并通过三端 `nix eval` 校验后直接推送到 `main`。

## 灵感来源

本项目深受以下仓库启发：

1. [mitchellh/nixos-config](https://github.com/mitchellh/nixos-config)
2. [ryan4yin/nix-darwin-kickstarter](https://github.com/ryan4yin/nix-darwin-kickstarter)
3. [ryan4yin/nixos-and-flakes-book](https://github.com/ryan4yin/nixos-and-flakes-book)
