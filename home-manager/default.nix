{
  name,
  platform,
  profile ? "full",
  lib,
  ...
}: let
  isLinux = platform == "linux";
  isDarwin = platform == "darwin";
  isRouter = profile == "router";

  # Return every .nix file in a directory in a stable order.
  nixFilesIn = dir:
    lib.sort builtins.lessThan (
      lib.filter (fileName: lib.hasSuffix ".nix" fileName)
      (builtins.attrNames (builtins.readDir dir))
    );

  # Convert ./folder + ["a.nix" "b.nix"] into importable paths.
  # Use builtins.pathExists because Nix does not copy empty directories to the store.
  modulesFrom = dir: if builtins.pathExists dir then map (fileName: dir + "/${fileName}") (nixFilesIn dir) else [];

  # Shared Home Manager modules loaded on every platform.
  # Router profile replaces public/pkgs.nix with router/pkgs.nix to stay lightweight.
  publicModules =
    lib.filter
    (path: !(isRouter && baseNameOf path == "pkgs.nix"))
    (modulesFrom ./public);

  # Platform-specific modules are kept separate so it is obvious
  # which files are only meant for Linux or macOS.
  linuxModules = modulesFrom ./linux;
  routerModules = modulesFrom ./router;

  darwinModules = modulesFrom ./darwin;

  platformModules =
    if isRouter
    then routerModules
    else if isLinux
    then linuxModules
    else if isDarwin
    then darwinModules
    else throw "home-manager/default.nix expects platform to be either \"linux\" or \"darwin\"";

  homeDirectory =
    if isLinux
    then "/home/${name}"
    else if isDarwin
    then "/Users/${name}"
    else throw "home-manager/default.nix expects platform to be either \"linux\" or \"darwin\"";
in {
  # Basic Home Manager identity for the current user.
  home = {
    username = name;
    inherit homeDirectory;
    stateVersion = "26.05";
  };

  programs.home-manager.enable = true;

  # Import shared modules first, then the platform-specific overrides.
  imports = publicModules ++ platformModules;
}
