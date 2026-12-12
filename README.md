# Rick's Dotfiles

基于 Nix Flakes 管理的跨平台开发环境配置。

## 支持平台

- **macOS**：`darwinConfigurations.mac`（nix-darwin + 内嵌 Home Manager + nix-homebrew）
- **Linux 桌面 / 服务器**：`homeConfigurations.linux`（独立 Home Manager，完整开发工具链）
- **Linux 轻量路由 / 低配设备**：`homeConfigurations.router`（独立 Home Manager，精简 CLI 工具集）

## 项目结构

- `flake.nix`：Flake 依赖、动态用户/主机名/架构检测，以及 `mac`、`linux`、`router` 三个部署入口。
- `home-manager/common/`：三端共享的 Home Manager 基础模块（`zsh`、`atuin`、`starship`、`git`、`ssh`、`core`）与基础 CLI 工具包。
- `home-manager/profiles/`：显式组合各平台环境差异（`workstation.nix`、`darwin.nix`、`linux.nix`、`router.nix`）。
- `machines/darwin/`：macOS 系统级配置（`system.nix`、`defaults.nix`、`homebrew.nix`）；如需针对特定 Mac 覆盖配置，可按需新增 `machines/hosts/<HostName>.nix`。
- `machines/scripts/`：配置文件软链接、Nix 镜像源初始化及代理设置脚本。
- `config/`：各软件的原生配置文件。

## 使用方法

### 前置条件

1. 安装 Nix（推荐使用 Determinate / Lix 安装器）：
   ```bash
   curl -sSf -L https://install.lix.systems/lix | sh -s -- install
   ```
2. **macOS（可选）**：
   - 1Password（用于同步 SSH 密钥）
3. **Linux**：
   - 安装 [Standalone Home Manager](https://nix-community.github.io/home-manager/index.xhtml#sec-flakes-standalone)
   - 安装 `make`（例如 `sudo apt-get install make`）

### 部署说明

`Makefile` 会自动识别当前用户名（`id -un`）、主机名（`hostname -s`）与 CPU 架构，**不写死用户名或电脑名**。

在新机器（多用户 `nix-daemon`）首次部署时，构建前会自动检查 `/etc/nix/`：若未配置清华镜像源或当前用户/`root` 不在 `trusted-users` 中，会自动申请一次 `sudo` 写入配置并重启 `nix-daemon`（配置完成后后续运行自动跳过，也可手动执行 `make setup-nix-mirror`）。

#### macOS

```bash
make deploy-mac
```

如需手动指定用户或主机名（任意主机名的 Mac 均可直接部署，仅在需要针对单台机器做差异配置时才新建 `machines/hosts/<HostName>.nix`）：

```bash
make deploy-mac USER=alice
make deploy-mac HOST=OfficeMac
```

> **提示**：部分 macOS 系统偏好设置需要注销并重新登录后才会完全生效。

#### Linux（完整版）

```bash
make deploy-linux
```

#### Linux 路由（轻量版）

```bash
make deploy-router
```

### 常用维护命令

```bash
make deploy-mac-dry       # macOS 干跑检查
make deploy-linux-dry     # Linux 干跑检查
make deploy-router-dry    # Router 干跑检查
make setup-nix-mirror     # 手动配置系统级清华镜像源与 trusted-users
make update               # 更新 flake.lock
make fmt                  # 使用 alejandra 格式化所有 Nix 文件
make gc-mac / make gc-linux / make gc-router  # 清理历史 generation、Nix 缓存与无用 Nix store（macOS 含 Homebrew 清理）
```

## 灵感来源

本项目深受以下仓库启发：

1. [mitchellh/nixos-config](https://github.com/mitchellh/nixos-config)
2. [ryan4yin/nix-darwin-kickstarter](https://github.com/ryan4yin/nix-darwin-kickstarter)
3. [ryan4yin/nixos-and-flakes-book](https://github.com/ryan4yin/nixos-and-flakes-book)
