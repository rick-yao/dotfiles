{
  lib,
  pkgs,
  profile ? "full",
  ...
}: {
  programs = {
    eza = {
      enable = true;
      enableZshIntegration = false;
    };

    yazi = {
      enable = true;
      package = lib.mkIf (profile == "router") pkgs.yazi-unwrapped;
    };

    fzf = {
      enable = true;
      enableZshIntegration = true;
      historyWidget.command = "";
    };
  };
}
