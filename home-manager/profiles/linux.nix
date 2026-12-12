{
  lib,
  pkgs,
  ...
}: {
  imports = [
    ../common
    ./workstation.nix
  ];

  # User-level Nix settings (~/.config/nix/nix.conf) for standalone Home Manager on Linux.
  nix = {
    package = pkgs.nix;
    settings = {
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
      experimental-features = ["nix-command" "flakes"];
      auto-optimise-store = true;
    };
  };

  home.packages =
    (with pkgs; [
      _1password-cli
      cmake
      gcc
      libsecret
      ncdu
      pandoc
      pnpm
      python314
      uv
      yarn
    ])
    ++ lib.optionals pkgs.stdenv.hostPlatform.isx86_64 (with pkgs; [
      # Intel VA-API drivers for ffmpeg hardware acceleration (x86_64 only)
      intel-media-driver # iHD
      intel-vaapi-driver # i965
      libva
      libva-utils
    ]);

  programs.zsh.envExtra = lib.optionalString pkgs.stdenv.hostPlatform.isx86_64 ''
    export LIBVA_DRIVER_NAME="iHD"
    export LIBVA_DRIVERS_PATH="${pkgs.intel-media-driver}/lib/dri:${pkgs.intel-vaapi-driver}/lib/dri"
  '';
}
