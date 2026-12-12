{
  user,
  homeDirectory,
  ...
}: {
  imports = [
    ./core.nix
    ./git.nix
    ./ssh.nix
    ./zsh.nix
    ./atuin.nix
    ./starship.nix
    ./packages.nix
  ];

  home = {
    username = user;
    inherit homeDirectory;
    stateVersion = "26.05";
  };

  programs.home-manager.enable = true;
}
