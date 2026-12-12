{pkgs, ...}: {
  imports = [
    ../common
  ];

  # Keep router closure small: avoid wrapping yazi with heavy preview dependencies.
  programs.yazi.package = pkgs.yazi-unwrapped;

  home.packages = [pkgs.ncdu];
}
