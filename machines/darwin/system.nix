{
  lib,
  pkgs,
  user,
  homeDirectory,
  hostName ? "",
  ...
}: {
  # Hostname is only managed when explicitly provided (e.g. via NIX_HOSTNAME),
  # so deploying on a new Mac will never accidentally overwrite its name.
  networking = lib.mkIf (hostName != "") {
    inherit hostName;
    computerName = hostName;
  };
  system.defaults.smb.NetBIOSName = lib.mkIf (hostName != "") hostName;

  system = {
    primaryUser = user;
    stateVersion = 5;
  };

  users.users.${user} = {
    home = homeDirectory;
    description = user;
  };

  # Nix daemon and /etc/nix/nix.conf are managed externally (Determinate Nix / Lix installer).
  nix.enable = false;
  programs.nix-index.enable = true;

  environment = {
    variables.EDITOR = "nvim";
    shells = [pkgs.zsh];
  };

  # Create /etc/zshenv and /etc/zshrc that load the nix-darwin environment.
  # Disable redundant system-level compinit/bashcompinit/promptinit because
  # Home Manager handles completion and Starship handles the prompt.
  programs.zsh = {
    enable = true;
    enableGlobalCompInit = false;
    enableBashCompletion = false;
    promptInit = "";
  };

  security.pam.services.sudo_local = {
    touchIdAuth = true;
    watchIdAuth = true;
  };
}
