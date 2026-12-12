{
  lib,
  hostName ? "",
  ...
}: let
  hostConfig = ../hosts/${hostName}.nix;
in {
  imports =
    [
      ./system.nix
      ./defaults.nix
      ./homebrew.nix
    ]
    # Optional per-host overrides: add machines/hosts/<HostName>.nix only when a Mac needs overrides.
    ++ lib.optional (hostName != "" && builtins.pathExists hostConfig) hostConfig;
}
