{pkgs, ...}: {
  # Core CLI tools shared across all targets (macOS, Linux desktop/server, and router).
  home.packages = with pkgs; [
    bat
    btop
    curlie
    duf
    dust
    fd
    fnm
    gnused
    gping
    htop
    iperf3
    jq
    lazydocker
    lazygit
    neovim
    ripgrep
    smartmontools
    tailspin
    tmux
    unzip
    wget
    xh
    zoxide
  ];
}
