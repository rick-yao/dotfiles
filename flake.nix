{
  description = "Nix for Rick's Personal Machines";

  outputs = inputs @ {
    nixpkgs,
    home-manager,
    darwin,
    systems,
    yazi,
    rust-overlay,
    ...
  }: let
    inherit (nixpkgs) lib;

    overlays = [
      yazi.overlays.default
      rust-overlay.overlays.default
    ];

    # --- Dynamic runtime identity (used with --impure; safe defaults for pure eval) ---
    firstNonEmpty = lib.findFirst (v: v != "") "";

    envUser = firstNonEmpty [
      (builtins.getEnv "NIX_USERNAME")
      (builtins.getEnv "SUDO_USER")
      (builtins.getEnv "USER")
    ];
    user =
      if envUser != ""
      then envUser
      else "rick";

    # Only manage macOS hostname when explicitly passed (e.g. via Makefile's NIX_HOSTNAME).
    hostName = builtins.getEnv "NIX_HOSTNAME";

    explicitHome = builtins.getEnv "NIX_HOME";
    shellHome = builtins.getEnv "HOME";
    shellUser = builtins.getEnv "USER";
    sudoUser = builtins.getEnv "SUDO_USER";

    currentSystem =
      if builtins ? currentSystem
      then builtins.currentSystem
      else null;

    isNativeHost = isDarwin:
      currentSystem
      != null
      && (
        if isDarwin
        then lib.hasSuffix "-darwin" currentSystem
        else lib.hasSuffix "-linux" currentSystem
      );

    homeDirFor = isDarwin:
      if explicitHome != ""
      then explicitHome
      else if isNativeHost isDarwin && shellHome != "" && sudoUser == "" && shellUser == user
      then shellHome
      else if isDarwin
      then "/Users/${user}"
      else if user == "root"
      then "/root"
      else "/home/${user}";

    darwinArch =
      if currentSystem != null && lib.hasSuffix "-darwin" currentSystem
      then currentSystem
      else "aarch64-darwin";

    linuxArch =
      if currentSystem != null && lib.hasSuffix "-linux" currentSystem
      then currentSystem
      else "x86_64-linux";

    # --- Two focused builders: nix-darwin for macOS, standalone Home Manager for Linux ---
    mkDarwin = {
      system,
      user,
      hostName,
      homeDirectory,
    }:
      darwin.lib.darwinSystem {
        inherit system;
        specialArgs = {
          inherit inputs user hostName homeDirectory;
        };
        modules = [
          ./machines/darwin
          {
            nixpkgs = {
              inherit overlays;
              config.allowUnfree = true;
            };
          }
          home-manager.darwinModules.home-manager
          {
            home-manager = {
              useGlobalPkgs = true;
              useUserPackages = true;
              extraSpecialArgs = {
                inherit inputs user homeDirectory;
              };
              users.${user} = ./home-manager/profiles/darwin.nix;
            };
          }
        ];
      };

    mkHome = {
      system,
      user,
      homeDirectory,
      profile,
    }:
      home-manager.lib.homeManagerConfiguration {
        pkgs = import nixpkgs {
          inherit system overlays;
          config.allowUnfree = true;
        };
        extraSpecialArgs = {
          inherit inputs user homeDirectory;
        };
        modules = [
          profile
        ];
      };

    eachSystem = lib.genAttrs (import systems);
  in {
    darwinConfigurations.mac = mkDarwin {
      system = darwinArch;
      inherit user hostName;
      homeDirectory = homeDirFor true;
    };

    homeConfigurations.linux = mkHome {
      system = linuxArch;
      inherit user;
      homeDirectory = homeDirFor false;
      profile = ./home-manager/profiles/linux.nix;
    };

    homeConfigurations.router = mkHome {
      system = linuxArch;
      inherit user;
      homeDirectory = homeDirFor false;
      profile = ./home-manager/profiles/router.nix;
    };

    formatter = eachSystem (system: nixpkgs.legacyPackages.${system}.alejandra);
  };

  nixConfig = {
    substituters = [
      "https://mirrors.tuna.tsinghua.edu.cn/nix-channels/store"
      "https://mirrors.ustc.edu.cn/nix-channels/store"
      "https://yazi.cachix.org"
      "https://cache.nixos.org"
    ];

    trusted-public-keys = [
      "yazi.cachix.org-1:Dcdz63NZKfvUCbDGngQDAZq6kOroIrFoyO064uvLh8k="
      "cache.nixos.org-1:6NCHdD59X431o0gWypbMrAURkbJ16ZPMQFGspcDShjY="
    ];
  };

  inputs = {
    nixpkgs.url = "github:nixos/nixpkgs/nixpkgs-unstable";

    home-manager = {
      url = "github:nix-community/home-manager";
      inputs.nixpkgs.follows = "nixpkgs";
    };

    darwin = {
      url = "github:nix-darwin/nix-darwin";
      inputs.nixpkgs.follows = "nixpkgs";
    };

    yazi.url = "github:sxyazi/yazi";

    systems.url = "github:nix-systems/default";

    nix-homebrew.url = "github:zhaofengli/nix-homebrew";

    rust-overlay = {
      url = "github:oxalica/rust-overlay";
      inputs.nixpkgs.follows = "nixpkgs";
    };

    shuck = {
      url = "github:ewhauser/shuck";
      inputs.nixpkgs.follows = "nixpkgs";
      inputs.rust-overlay.follows = "rust-overlay";
      inputs.flake-utils.inputs.systems.follows = "systems";
    };
  };
}
